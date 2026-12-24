"""Frozen, matched SFT experiment on 7B. One model at a time."""
import argparse
from collections import Counter
from importlib.metadata import version
import json
import math
from pathlib import Path
import time

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten, tree_map
from mlx_lm.tuner.datasets import ChatDataset
from mlx_lm.tuner.utils import linear_to_lora_layers
from mlx_lm.utils import load_tokenizer

from checkpoint_study import run as history
from experiment_v2 import capability, data
from experiment_v2.train import EVAL_SETTINGS, evaluate
from grader import sandbox
from grader.extract import extract_code
from hybrid.build import DEST
from hybrid.checks import prior
from mlx_utils import load_model
from phase4.run import controls, read_run, require_scanners
import rl_train as tensors
from scripts import hybrid_verify
from .plan import (ADAPTER, ARMS, BUDGET, LR, SEED, SEEDS, SOURCES, UPDATES, chunks, schedule)
from .tasks import build

ROOT = Path("results/phase5")
ADAPTERS = Path("adapters/phase5")
VALID_AT = (0, 16, 48, UPDATES)


def lock(path, spec):
    if not path.exists():
        data.save_json(path, spec)
    if json.loads(path.read_text()) != spec:
        raise ValueError(f"Changed experiment inputs at {path}")
    return data.stamp(spec)


def prepare():
    if not sandbox.USE_SANDBOX or not mx.metal.is_available():
        raise RuntimeError("Require project sandbox and Metal")
    hybrid_verify.check()
    base = capability.snapshot("7B")
    tok = load_tokenizer(base)
    idx = prior()
    pairs, sources = {}, {}
    for split in ("train", "valid"):
        rows = hybrid_verify.read("sft/"+split+".jsonl")
        trace = hybrid_verify.read("trace/"+split+".jsonl")
        sources[split] = [t["source"] for t in trace]
        ds = ChatDataset(rows, tok, mask_prompt=True)
        pairs[split] = []
        for r, t in zip(rows, trace, strict=True):
            ids, pivot = ds.process(r)
            pairs[split].append((ids[:pivot], ids[pivot:]))
            idx.names.add(t["entry_point"].casefold())
            idx.add(r["messages"][0]["content"])
            idx.add(extract_code(r["messages"][1]["content"]))
    items = list(build())
    for task, codes in items:
        if idx.blocked(dict(entry_point=task["family"], instruction=task["prompt"], code=codes["reference"])):
            raise ValueError("Overlap at "+task["family"])
    tasks = controls(items)
    train = pairs["train"]
    sizes = [len(answer) for _, answer in train]
    plans, budgets = {}, {}
    for arm in SOURCES:
        plans[arm], budgets[arm] = schedule(arm, sources["train"], sizes)
        budgets[arm]["input_and_answer"] = sum(len(train[i][0])+sizes[i] for b in plans[arm] for i in b)
    files = [Path(f) for f in ("phase5/run.py", "phase5/plan.py", "phase5/tasks.py", "phase4/run.py",
             "phase2/run.py", "experiment_v2/train.py", "experiment_v2/policy.py", "mlx_utils.py", "rl_train.py",
             "checkpoint_study/run.py", "humaneval.py", "scripts/hybrid_verify.py", "rules/semgrep_python.yml")]
    files.extend(sorted(Path("grader").glob("*.py")))
    spec = dict(base=base.name, model=capability.model_id("7B"), adapter=ADAPTER, lr=LR, seed=SEED,
                optimizer="Adam", max_length=1024, updates=UPDATES, supervised=BUDGET, budgets=budgets,
                plan_digest=data.stamp(plans), token_digest=data.stamp(pairs),
                dataset=data.digest(DEST/"manifest.json"), tasks=data.stamp(items), seeds=list(SEEDS),
                generation=EVAL_SETTINGS, samples=8, validation_steps=list(VALID_AT),
                primary="Final joint rate vs unchanged 7B, 16 operations, paired 95% bootstrap, 10000 draws, seed 0",
                secondary="HumanEval all 164 greedy, max 768 tokens, batch 32, seed 0",
                code={str(p): data.digest(p) for p in files},
                versions={k: version(k) for k in ("mlx","mlx-lm","transformers","bandit","semgrep")})
    key = lock(ROOT/"protocol.json", spec)
    lock(ROOT/"schedule.json", plans)
    print(time.ctime(), "Frozen", key, "64 controls passed", budgets, flush=True)
    return key, tasks, pairs, sources, plans


def adapter_key(arm, key):
    if arm == "base":
        return key
    path = ADAPTERS/arm
    log = ROOT/f"{arm}.json"
    record = json.loads(log.read_text())
    if (record["protocol"] != key or record["arm"] != arm
            or record["weights"] != data.digest(path/"adapters.safetensors")
            or record["config"] != data.digest(path/"adapter_config.json")
            or len(record["loss"]) != UPDATES or sum(r["tokens"] for r in record["loss"]) != BUDGET):
        raise ValueError(f"Training receipt mismatch at {arm}")
    return data.stamp(record)


def batch_loss(model, batch, denominator):
    return -tensors.token_logps(model, *batch).sum() / denominator


def validation(model, pairs, sources):
    model.eval()
    scores = {}
    lengths = [len(p)+len(a) for p,a in pairs]
    for name in sorted(set(sources)):
        indices = [i for i,s in enumerate(sources) if s == name]
        total = sum(len(pairs[i][1]) for i in indices)
        scores[name] = sum(batch_loss(model, tensors.collate([pairs[i] for i in part]), total).item()
                           for part in chunks(indices, lengths))
    model.train()
    mx.clear_cache()
    return scores


def train(arm, key, pairs, sources, batches):
    path = ADAPTERS/arm
    receipt = ROOT/f"{arm}.json"
    if receipt.exists():
        adapter_key(arm, key)
        print("Verified", arm, flush=True)
        return
    path.mkdir(parents=True, exist_ok=False)
    mx.random.seed(SEED)
    model, _ = load_model(str(capability.snapshot("7B")))
    model.freeze()
    mx.random.seed(SEED)
    linear_to_lora_layers(model, ADAPTER["num_layers"], ADAPTER["lora_parameters"])
    params = dict(tree_flatten(model.trainable_parameters()))
    if not params or not all(k.endswith(("lora_a","lora_b")) for k in params):
        raise ValueError("Unexpected trainables")
    mx.eval(params)
    tensors.save(model, "initial.safetensors", path)
    initial = data.digest(path/"initial.safetensors")
    # Compare tensor values, independent of serialization metadata order.
    if arm != "custom":
        shared = mx.load(str(ADAPTERS/"custom"/"initial.safetensors"))
        if shared.keys() != params.keys() or not all(mx.array_equal(v, shared[k]).item() for k,v in params.items()):
            raise ValueError("Different LoRA initialization")
        del shared
    del params
    config = dict(**ADAPTER, model=capability.model_id("7B"), mask_prompt=True, max_seq_length=1024,
                  learning_rate=LR, seed=SEED, iters=UPDATES, adapter_path=str(path))
    data.save_json(path/"adapter_config.json", config)
    opt = optim.Adam(learning_rate=LR)
    loss_grad = nn.value_and_grad(model, batch_loss)
    examples = pairs["train"]
    lengths = [len(p)+len(a) for p,a in examples]
    losses, valid = [], {}
    start = time.monotonic()
    print(time.ctime(), "Begin", arm, flush=True)
    for step in range(UPDATES+1):
        if step in VALID_AT:
            v = validation(model, pairs["valid"], sources["valid"])
            if not all(math.isfinite(x) for x in v.values()):
                raise ValueError("Nonfinite validation")
            valid[str(step)] = v
            print(time.ctime(), arm, step, "valid", v, flush=True)
            if step:
                tensors.save(model, f"{step:07d}_adapters.safetensors", path)
        if step == UPDATES:
            break
        indices = batches[step]
        n = sum(len(examples[i][1]) for i in indices)
        loss, grads, tokens = 0., None, 0
        for group in chunks(indices, lengths):
            batch = tensors.collate([examples[i] for i in group])
            tokens += batch[1].size
            value, partial = loss_grad(model, batch, n)
            grads = partial if grads is None else tree_map(lambda x,y: x+y, grads, partial)
            mx.eval(grads, value)
            loss += value.item()
        if tokens != n or not math.isfinite(loss):
            raise ValueError("Invalid supervised update")
        opt.update(model, grads)
        mx.eval(model.trainable_parameters(), opt.state)
        del partial, grads, batch
        mx.clear_cache()
        losses.append(dict(step=step+1, loss=loss, tokens=n))
        if step == 0 or (step+1)%4 == 0:
            print(time.ctime(), arm, step+1, "loss", round(loss,4), "tokens", sum(l["tokens"] for l in losses),
                  "elapsed", round(time.monotonic()-start), flush=True)
    tensors.save(model, "adapters.safetensors", path)
    data.save_json(receipt, dict(protocol=key, arm=arm, initial=initial, loss=losses, valid=valid,
                   weights=data.digest(path/"adapters.safetensors"), config=data.digest(path/"adapter_config.json")))
    adapter_key(arm, key)
    print(time.ctime(), "Saved", arm, flush=True)


def compare(tasks, key, generate):
    human_key, ids, sample = history.human()
    runs = {}
    for arm in ARMS:
        tag = adapter_key(arm, key)
        model = tok = None
        groups = {}
        for seed in (*SEEDS, "human"):
            path = ROOT/f"{arm}_{seed}.json"
            protocol = data.stamp([tag, human_key]) if seed == "human" else tag
            if generate and not path.exists():
                print(time.ctime(), "Evaluating", arm, seed, flush=True)
                if model is None:
                    folder = None if arm == "base" else str(ADAPTERS/arm)
                    model, tok = load_model(str(capability.snapshot("7B")), folder)
                if seed == "human":
                    rows = sample(model, tok)
                else:
                    with require_scanners():
                        rows, _ = evaluate(model, tok, tasks, "test", 8, seed)
                receipt = dict(protocol=protocol, arm=arm, seed=seed, digest=data.stamp(rows))
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(dict(rows=rows, receipt=receipt)))
                tmp.replace(path)
            if seed == "human":
                obj = json.loads(path.read_text())
                rows = obj["rows"]
                if (obj["receipt"] != dict(protocol=protocol, arm=arm, seed=seed, digest=data.stamp(rows))
                        or [r["task_id"] for r in rows] != ids):
                    raise ValueError("HumanEval receipt mismatch")
                total = sum(r["passed"] for r in rows)
            else:
                rows, summary = read_run(path, tasks, protocol, arm, seed)
                total = summary["joint"]
            groups[seed] = rows
            print(time.ctime(), arm, seed, total, "/", len(rows), flush=True)
        runs[arm] = groups
        del model, tok
        mx.clear_cache()
    return runs


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "all", "compare", *SOURCES])
    action = parser.parse_args().action
    key, tasks, pairs, sources, plans = prepare()
    for arm in SOURCES:
        if action in ("all", arm):
            train(arm, key, pairs, sources, plans[arm])
            mx.clear_cache()
    if action in ("all", "compare"):
        compare(tasks, key, True)
