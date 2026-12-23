"""Opt-in V2 training. No V1 logger, checkpoint writer or benchmark entry point is used."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import random
import shutil

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_map
from mlx_lm import batch_generate
from mlx_lm.sample_utils import make_sampler

import rl_train as rl
from grader.grade import grade_batch, write_jsonl
from mlx_utils import chat_ids
from . import data
from .policy import (BATCH, GROUP, GROUPS, MAX_DRAWS, METHODS, SEEDS, STEPS, VALID_N,
                     balanced, binary, collect_groups, mixed_pool, scores, select)

LR = {"sft": 1e-6, "dpo": 1e-6, "grpo": 3e-6}
BETA = 0.1
KL = 0.04
MICRO = 4
WORKERS = min(11, os.cpu_count() or 8)
EVAL_BATCH = 32
EVAL_SETTINGS = dict(max_tokens=768, temp=0.8, top_p=0.95, batch=EVAL_BATCH, workers=WORKERS)
ROLLOUT_SETTINGS = dict(completion_batch_size=48, prefill_batch_size=16)


def evaluate(model, tok, tasks, split, n, seed, *, system=None):
    if split not in ("valid", "test", "retention"):
        raise ValueError("Unknown local split")
    subset = {k: t for k, t in tasks.items() if t["split"] == split}
    keys = [k for k in sorted(subset) for _ in range(n)]
    encoded = {k: chat_ids(tok, t["prompt"], system) if system else chat_ids(tok, t["prompt"])
               for k, t in subset.items()}
    model.eval()
    try:
        # Keep the original MLX sampling order. Only CPU work runs on another thread.
        mx.random.seed(seed)
        sampler = make_sampler(temp=EVAL_SETTINGS["temp"], top_p=EVAL_SETTINGS["top_p"])
        jobs = []
        with ThreadPoolExecutor(max_workers=1) as grading:
            for start in range(0, len(keys), EVAL_BATCH):
                group = keys[start:start + EVAL_BATCH]
                response = batch_generate(model, tok, prompts=[encoded[k] for k in group],
                                          sampler=sampler, max_tokens=EVAL_SETTINGS["max_tokens"])
                chunk = [dict(task_id=k, sample_idx=(start+i) % n, completion=text)
                         for i, (k, text) in enumerate(zip(group, response.texts, strict=True))]
                jobs.append(grading.submit(grade_batch, chunk, subset, workers=WORKERS))
            rows = [row for job in jobs for row in job.result()]
    finally:
        model.train()
    for row in rows:
        row["joint"] = row["reward"]
    return rows, scores(rows, tasks, split, n)


def initial_validation(model, tok, tasks, seed, manifest):
    """The three arms start at exactly the same weights. Share only within a seed."""
    root = Path(__file__).resolve().parents[1]
    sources = [*sorted((root / "grader").glob("*.py")), root / "rules/semgrep_python.yml",
               root / "mlx_utils.py", Path(__file__), root / "experiment_v2/policy.py"]
    spec = dict(init=data.WEIGHTS, config=data.digest(data.INIT / "adapter_config.json"),
                manifest=manifest, seed=12000 + seed, n=VALID_N, generation=EVAL_SETTINGS,
                sources=[data.digest(p) for p in sources])
    path = data.RESULTS / "frozen_validation" / (data.stamp(spec) + ".json")
    if path.exists():
        saved = json.loads(path.read_text())
        rows = saved["rows"]
        if saved["spec"] != spec or saved["digest"] != data.stamp(rows):
            raise ValueError("Invalid frozen validation cache")
        return rows, scores(rows, tasks, "valid", VALID_N)
    rows, score = evaluate(model, tok, tasks, "valid", VALID_N, spec["seed"])
    data.save_json(path, dict(spec=spec, rows=rows, digest=data.stamp(rows)))
    return rows, score


def sft_loss(model, batch):
    logp = rl.token_logps(model, *batch)
    return -logp.sum() / batch[2].sum()


def reference_scores(model, reference, batches):
    current = rl.snapshot(model)
    try:
        model.update(reference)
        values = []
        for batch in batches:
            value = rl.token_logps(model, *batch)
            mx.eval(value)
            values.append(value)
            mx.clear_cache()
        return values
    finally:
        model.update(current)


def apply(model, opt, grads):
    grads, norm = optim.clip_grad_norm(grads, 1.0)
    if not math.isfinite(norm.item()):
        raise ValueError("Non-finite gradient")
    opt.update(model, grads)
    mx.eval(model.trainable_parameters(), opt.state)
    mx.clear_cache()
    return norm.item()


def offline_update(method, model, tok, opt, reference, chosen_rows):
    fields = ["chosen", "rejected"] if method == "dpo" else ["chosen"]
    pairs = [(chat_ids(tok, row["prompt"]), tok.encode(row[field], add_special_tokens=False) + [tok.eos_token_id])
             for field in fields for row in chosen_rows]
    batch = rl.collate(pairs)
    if method == "dpo":
        ref = reference_scores(model, reference, [batch])[0].sum(axis=1)
        (loss, _), grads = nn.value_and_grad(model, rl.dpo_loss)(model, batch, ref, BETA)
    else:
        loss, grads = nn.value_and_grad(model, sft_loss)(model, batch)
    if not math.isfinite(loss.item()):
        raise ValueError("Non-finite loss")
    return dict(loss=loss.item(), grad_norm=apply(model, opt, grads),
                rows=[dict(task_id=r["task_id"], family=r["family"], reason=r.get("reason"),
                           row_id=data.stamp(r)) for r in chosen_rows])


def rollout(model, tok, tasks, batch):
    keys = [row["task_id"] for row in batch for _ in range(GROUP)]
    if any(tasks[k]["split"] != "train" for k in keys):
        raise ValueError("Held-out rollout")
    encoded = {k: chat_ids(tok, tasks[k]["prompt"]) for k in dict.fromkeys(keys)}
    model.eval()
    try:
        generated = batch_generate(model, tok, prompts=[encoded[k] for k in keys],
                                   sampler=make_sampler(temp=1.0), max_tokens=512, return_token_ids=True,
                                   **ROLLOUT_SETTINGS)
    finally:
        model.train()
    rows = grade_batch([dict(task_id=k, completion=text)
                        for k, text in zip(keys, generated.texts, strict=True)], tasks, workers=WORKERS)
    for row, ids in zip(rows, generated.token_ids, strict=True):
        row["ids"] = ids + [tok.eos_token_id] if len(ids) < 512 else ids
        row["joint"] = row["reward"]
    return rl.chunks(rows, GROUP)


def policy_update(model, tok, opt, reference, tasks, groups):
    rows = [x for group in groups for x in group]
    if not rows:
        return dict(skipped=True)
    adv = rl.advantages([binary(x) for x in rows], GROUP)
    if any((a > 0) != bool(binary(x)) for a, x in zip(adv, rows, strict=True)):
        raise ValueError("Expected only mixed binary groups")
    order = sorted(range(len(rows)), key=lambda i: len(rows[i]["ids"]))
    chunks = rl.chunks(order, MICRO)
    encoded = {k: chat_ids(tok, tasks[k]["prompt"]) for k in dict.fromkeys(x["task_id"] for x in rows)}
    batches = [rl.collate([(encoded[rows[i]["task_id"]], rows[i]["ids"])
                           for i in indices]) for indices in chunks]
    refs = reference_scores(model, reference, batches)
    grad_fn = nn.value_and_grad(model, rl.grpo_loss)
    total, drift = None, 0.0
    for indices, batch, ref in zip(chunks, batches, refs, strict=True):
        # One on-policy update. The old-policy ratio starts at one.
        (_, kl), grads = grad_fn(model, batch, None, ref, mx.array([adv[i] for i in indices]), 0.2, KL)
        total = grads if total is None else tree_map(mx.add, total, grads)
        drift += kl
        mx.eval(total, drift)
        mx.clear_cache()
    total = tree_map(lambda g: g / len(rows), total)
    return dict(skipped=False, grad_norm=apply(model, opt, total), kl=drift.item() / len(rows))


def online_step(model, tok, opt, reference, tasks, pool, rng, counts, output):
    logged = []

    def draw(batch):
        groups = rollout(model, tok, tasks, batch)
        for group in groups:
            adv = rl.advantages([binary(x) for x in group], GROUP)
            group_id = len(logged) // GROUP
            for a, x in zip(adv, group, strict=True):
                logged.append(dict(group=group_id, task_id=x["task_id"], completion=x["completion"],
                                   tokens=len(x["ids"]), advantage=a, joint=binary(x), functional=x["functional"],
                                   secure=x["secure"], error_handling=x["error_handling"]))
        return groups

    groups, attempts = collect_groups(pool, draw, rng, counts)
    write_jsonl(output, logged)
    positive_failures = sum(x["advantage"] > 0 and not x["joint"] for x in logged)
    if positive_failures:
        raise ValueError("A failed check earned positive advantage")
    info = Counter(x["family"] for x in attempts if 0 < x["passes"] < GROUP)
    return dict(attempts=attempts, sampled=len(logged), tokens=sum(x["tokens"] for x in logged),
                positive_failures=positive_failures, informative=info,
                **policy_update(model, tok, opt, reference, tasks, groups))


def train(method, seed):
    if method not in METHODS or seed not in SEEDS:
        raise ValueError("Unregistered arm or seed")
    folder = data.ADAPTERS / method / str(seed)
    logs = data.RESULTS / method / str(seed)
    if folder.exists() or logs.exists():
        raise FileExistsError("V2 run already exists. Preserve previous runs.")
    tasks, sft, pairs, routes = data.load()
    pool = mixed_pool(tasks, routes)
    folder.mkdir(parents=True)
    logs.mkdir(parents=True)
    settings = dict(method=method, seed=seed, lr=LR[method], beta=BETA, kl=KL, batch=BATCH,
                    group=GROUP, groups=GROUPS, max_draws=MAX_DRAWS, steps=STEPS, valid_n=VALID_N,
                    generation=EVAL_SETTINGS, rollout=ROLLOUT_SETTINGS, init=data.WEIGHTS,
                    manifest=data.digest(data.DATA / "manifest.json"))
    data.save_json(logs / "settings.json", settings)
    rng, counts = random.Random(seed), Counter()
    mx.random.seed(seed)
    model, tok = rl.load_policy()
    reference = rl.snapshot(model)
    opt = optim.Adam(learning_rate=LR[method])
    history = {}
    for step in range(STEPS[-1] + 1):
        if step:
            mx.random.seed(seed * 10000 + step)
            if method == "grpo":
                result = online_step(model, tok, opt, reference, tasks, pool, rng, counts,
                                     logs / f"rollouts_{step}.jsonl")
            else:
                rows = (balanced(pairs, BATCH, rng, counts, "reason") if method == "dpo"
                        else balanced(sft, BATCH, rng, counts, "category"))
                result = offline_update(method, model, tok, opt, reference, rows)
            data.save_json(logs / f"step_{step}.json", result)
            print(method, seed, step, result.get("loss", result.get("informative")), flush=True)
        if step in STEPS:
            if step == 0:
                rows, history[step] = initial_validation(model, tok, tasks, seed, settings["manifest"])
            else:
                rows, history[step] = evaluate(model, tok, tasks, "valid", VALID_N, 12000 + seed)
            write_jsonl(logs / f"validation_{step}.jsonl", rows)
            if step:
                rl.save(model, f"step_{step}.safetensors", folder)
            print("validation", step, history[step]["macro"], flush=True)
    best = select(history)
    src = folder / f"step_{best}.safetensors" if best else data.INIT / "adapters.safetensors"
    weights = folder / "adapters.safetensors"
    shutil.copyfile(src, weights)
    config = json.loads((data.INIT / "adapter_config.json").read_text())
    config.update(adapter_path=str(folder), data=str(data.DATA), method=method, seed=seed,
                  resume_adapter_file=str(data.INIT / "adapters.safetensors"), iters=best,
                  learning_rate=LR[method])
    data.save_json(folder / "adapter_config.json", config)
    data.save_json(folder / "training.json", dict(**settings, kept_step=best, history=history,
                                                   weights=data.digest(weights),
                                                   config=data.digest(folder / "adapter_config.json")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("method", choices=METHODS)
    parser.add_argument("--seed", type=int, choices=SEEDS, required=True)
    args = parser.parse_args()
    train(args.method, args.seed)
