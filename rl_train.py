"""DPO and GRPO from the contract SFT checkpoint. Training families only.

    python rl_train.py dpo
    python rl_train.py grpo

Both start from adapters/contracts and use it as the frozen reference. DPO keeps the
checkpoint with the lowest loss on the family-separated validation pairs. GRPO keeps
its final step. No test or benchmark task is read here.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import random
import shutil
import time

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten, tree_map, tree_unflatten
from mlx_lm import batch_generate
from mlx_lm.sample_utils import make_sampler

from codesec.__main__ import fingerprint
from grader.grade import grade_batch, load_tasks, read_jsonl
from mlx_utils import DEFAULT_MODEL, chat_ids, load_model
from signal_data import LEGACY, OUT, WORK

INIT = Path("adapters/contracts")
LOGS = Path("results/rl")
DPO = dict(beta=0.1, lr=1e-6, warmup=20, batch=4, epochs=1, eval_every=13, clip_norm=1.0, seed=0)
GRPO = dict(iters=40, tasks=6, samples=8, inner_epochs=1, lr=3e-6, clip=0.2, kl=0.04, temp=1.0,
            max_tokens=512, micro=4, screen=4, clip_norm=1.0, seed=0)


# ---- pure helpers (tests/test_rl.py)

def shaped_reward(g):
    """1 for a full pass. Partial credit needs working code, so blanket rejection earns 0."""
    if g["reward"]:
        return 1.0
    if not g["functional"]:
        return 0.0
    return 0.4 + 0.2 * bool(g["secure"]) + 0.2 * bool(g["error_handling"])


def advantages(rewards, size):
    """Normalize within each prompt's group. A group with equal rewards contributes nothing."""
    out = []
    for i in range(0, len(rewards), size):
        group = rewards[i:i + size]
        mean = sum(group) / len(group)
        std = math.sqrt(sum((r - mean) ** 2 for r in group) / len(group))
        out += [(r - mean) / std if std > 1e-6 else 0.0 for r in group]
    return out


def collate(pairs, multiple=32):
    """pairs of (prompt ids, answer ids) -> inputs, answer targets, answer mask, answer positions."""
    width = max(len(p) + len(a) for p, a in pairs)
    width = 1 + multiple * math.ceil((width - 1) / multiple)
    ids = mx.array([p + a + [0] * (width - len(p) - len(a)) for p, a in pairs])
    spots = [(i, j) for i, (p, a) in enumerate(pairs) for j in range(len(p) - 1, len(p) + len(a) - 1)]
    rows, cols = (mx.array(x) for x in zip(*spots))
    mask = mx.zeros((len(pairs), width - 1)).at[rows, cols].add(1.0)
    return ids[:, :-1], ids[:, 1:][rows, cols], mask, rows, cols


def token_logps(model, inputs, targets, mask, rows, cols):
    """Per-token log probabilities, zero outside the answer.

    Vocabulary logits are only built for answer tokens. Building them for prompts and
    padding as well needed enough memory to push this Mac into swap.
    """
    hidden = model.model(inputs)[rows, cols]
    head = model.model.embed_tokens.as_linear if model.args.tie_word_embeddings else model.lm_head
    logp = -nn.losses.cross_entropy(head(hidden).astype(mx.float32), targets, reduction="none")
    return mx.zeros(mask.shape).at[rows, cols].add(logp)


def dpo_loss(model, batch, ref, beta):
    """First half of the batch is preferred, second half rejected."""
    margin = token_logps(model, *batch).sum(axis=1) - ref
    n = margin.shape[0] // 2
    margin = margin[:n] - margin[n:]
    return -nn.log_sigmoid(beta * margin).mean(), margin


def grpo_loss(model, batch, old, ref, adv, clip, kl):
    mask = batch[2]
    logp = token_logps(model, *batch)
    old = mx.stop_gradient(logp) if old is None else old  # first pass over fresh samples
    ratio = mx.exp(logp - old)
    adv = adv[:, None]
    gain = mx.minimum(ratio * adv, mx.clip(ratio, 1 - clip, 1 + clip) * adv)
    drift = mx.exp(ref - logp) - (ref - logp) - 1
    lengths = mask.sum(axis=1)
    per_sample = ((-gain + kl * drift) * mask).sum(axis=1) / lengths
    return per_sample.sum(), ((drift * mask).sum(axis=1) / lengths).sum()


# ---- shared setup

def load_policy():
    model, tok = load_model(DEFAULT_MODEL, str(INIT))
    model.freeze()
    model.unfreeze(keys=["lora_a", "lora_b"], strict=False)
    params = tree_flatten(model.trainable_parameters())
    saved = mx.load(str(INIT / "adapters.safetensors"))
    if {k for k, _ in params} != set(saved):
        raise ValueError("Trainable parameters differ from the SFT adapter")
    model.train()
    return model, tok


def snapshot(model):
    # Copies, so later in-place module updates cannot reach the reference.
    copy = tree_map(lambda x: mx.array(x), model.trainable_parameters())
    mx.eval(copy)
    return copy


def save(model, name, folder):
    folder.mkdir(parents=True, exist_ok=True)
    mx.save_safetensors(str(folder / name), dict(tree_flatten(model.trainable_parameters())))


def finish(model, folder, method, settings, extra):
    save(model, "adapters.safetensors", folder)
    config = json.loads((INIT / "adapter_config.json").read_text())
    config.update(adapter_path=str(folder), resume_adapter_file=str(INIT / "adapters.safetensors"),
                  method=method, learning_rate=settings["lr"])
    (folder / "adapter_config.json").write_text(json.dumps(config, indent=4) + "\n")
    stamp = dict(method=method, settings=settings, init=fingerprint(INIT / "adapters.safetensors"),
                 manifest=fingerprint(OUT / "manifest.json"),
                 weights=fingerprint(folder / "adapters.safetensors"), **extra)
    (folder / "training.json").write_text(json.dumps(stamp, indent=2) + "\n")
    print("saved", folder, flush=True)


def logger(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)

    def log(row, show=True):
        with path.open("a") as f:
            f.write(json.dumps(row) + "\n")
        if show:
            print(json.dumps(row), flush=True)
    return log


def chunks(items, n):
    return [items[i:i + n] for i in range(0, len(items), n)]


# ---- DPO

def train_dpo(folder, limit=None):
    cfg = DPO
    log = logger(LOGS / f"{folder.name}.log.jsonl")
    model, tok = load_policy()
    eos = tok.eos_token_id

    def encode(split):
        rows = []
        for r in read_jsonl(OUT / f"dpo/{split}.jsonl"):
            p = chat_ids(tok, r["prompt"])
            rows.append([(p, tok.encode(r[k], add_special_tokens=False) + [eos])
                         for k in ("chosen", "rejected")])
        rows.sort(key=lambda row: max(len(p) + len(a) for p, a in row))
        batches = []
        for group in chunks(rows, cfg["batch"]):
            batch = collate([r[0] for r in group] + [r[1] for r in group])
            # The policy still equals the reference here, so these are reference scores.
            ref = token_logps(model, *batch).sum(axis=1)
            mx.eval(batch, ref)
            mx.clear_cache()
            batches.append((batch, ref, len(group)))
        return batches

    train, valid = encode("train"), encode("valid")
    grad_fn = nn.value_and_grad(model, dpo_loss)
    opt = optim.Adam(learning_rate=optim.join_schedules(
        [optim.linear_schedule(0.0, cfg["lr"], cfg["warmup"]), lambda _: mx.array(cfg["lr"])], [cfg["warmup"]]))
    rng = random.Random(cfg["seed"])
    history = {}

    def validate(step):
        total, margins = 0.0, []
        for batch, ref, n in valid:
            loss, margin = dpo_loss(model, batch, ref, cfg["beta"])
            total += loss.item() * n
            margins += margin.tolist()
            mx.clear_cache()
        history[step] = total / len(margins)
        log(dict(step=step, valid_loss=history[step],
                 valid_preferred=sum(m > 0 for m in margins) / len(margins),
                 valid_margin=sum(margins) / len(margins)))

    order = [b for _ in range(cfg["epochs"]) for b in rng.sample(train, len(train))][:limit]
    validate(0)
    start, recent = time.time(), []
    for step, (batch, ref, n) in enumerate(order, 1):
        (loss, margin), grads = grad_fn(model, batch, ref, cfg["beta"])
        grads, norm = optim.clip_grad_norm(grads, cfg["clip_norm"])
        opt.update(model, grads)
        mx.eval(model.trainable_parameters(), opt.state, loss, margin, norm)
        if not math.isfinite(loss.item()):
            raise RuntimeError(f"Loss diverged at step {step}")
        recent.append((loss.item(), margin.mean().item()))
        if step % 10 == 0 or step == len(order):
            log(dict(step=step, of=len(order), loss=sum(r[0] for r in recent) / len(recent),
                     margin=sum(r[1] for r in recent) / len(recent), grad_norm=norm.item(),
                     peak_gb=round(mx.get_peak_memory() / 1e9, 1), seconds=round(time.time() - start)))
            recent = []
        if step % cfg["eval_every"] == 0 or step == len(order):
            validate(step)
            save(model, f"{step:07d}_adapters.safetensors", folder)
        mx.clear_cache()
    best = min((s for s in history if s), key=history.get)
    model.load_weights(str(folder / f"{best:07d}_adapters.safetensors"), strict=False)
    finish(model, folder, "dpo", cfg, dict(steps=len(order), kept_step=best, valid_loss=history, pairs=sum(b[2] for b in train)))


# ---- GRPO

def training_pool():
    """Tasks behind the SFT and preference training rows, never a validation or test family."""
    tasks = load_tasks(extra=[LEGACY, WORK / "tasks.jsonl"])
    manifest = json.loads((OUT / "manifest.json").read_text())
    rows = {s: [r for k in ("sft", "dpo") for r in manifest[f"{k}/{s}"]["rows"]] for s in ("train", "valid")}
    held = {r["family"] for r in rows["valid"]}
    ids = sorted({r["task_id"] for r in rows["train"]})
    if any(r["family"] in held for r in rows["train"]) or any(tasks[k]["split"] != "train" for k in ids):
        raise ValueError("Held-out task in the GRPO pool")
    return {k: tasks[k] for k in ids}


def train_grpo(folder, limit=None):
    cfg = GRPO
    log = logger(LOGS / f"{folder.name}.log.jsonl")
    record = logger(LOGS / f"{folder.name}.samples.jsonl")
    model, tok = load_policy()
    eos = tok.eos_token_id
    reference = snapshot(model)
    pool = training_pool()
    prompts = {k: chat_ids(tok, t["prompt"]) for k, t in pool.items()}
    rng = random.Random(cfg["seed"])
    mx.random.seed(cfg["seed"])
    sampler = make_sampler(temp=cfg["temp"])

    def rollout(ids, n, step):
        keys = [k for k in ids for _ in range(n)]
        model.eval()
        answers, texts = [], []
        for group in chunks(keys, 48):
            out = batch_generate(model, tok, prompts=[prompts[k] for k in group], sampler=sampler,
                                 max_tokens=cfg["max_tokens"], return_token_ids=True)
            texts += out.texts
            # A truncated answer has no end token to learn from.
            answers += [t + [eos] if len(t) < cfg["max_tokens"] else t for t in out.token_ids]
        model.train()
        graded = grade_batch([dict(task_id=k, completion=t) for k, t in zip(keys, texts)], pool)
        rewards = [shaped_reward(g) for g in graded]
        for k, text, g, r in zip(keys, texts, graded, rewards):
            record(dict(step=step, task_id=k, completion=text, reward=r, joint=g["reward"],
                        functional=g["functional"], secure=g["secure"],
                        error_handling=g["error_handling"]), show=False)
        return keys, answers, graded, rewards

    # Tasks the SFT policy already always solves give no learning signal.
    ids = sorted(pool)[:4] if limit else sorted(pool)
    keys, _, graded, _ = rollout(ids, cfg["screen"], 0)
    solved = Counter()
    for k, g in zip(keys, graded):
        solved[k] += int(g["reward"])
    active = [k for k in ids if solved[k] < cfg["screen"]] or ids
    log(dict(step=0, pool=len(ids), active=len(active), joint=sum(solved.values()) / len(keys)))

    grad_fn = nn.value_and_grad(model, grpo_loss)
    opt = optim.Adam(learning_rate=cfg["lr"])
    queue, start = [], time.time()
    steps = limit or cfg["iters"]
    for step in range(1, steps + 1):
        while len(queue) < cfg["tasks"]:
            queue += rng.sample(active, len(active))
        ids, queue = queue[:cfg["tasks"]], queue[cfg["tasks"]:]
        keys, answers, graded, rewards = rollout(ids, cfg["samples"], step)
        adv = advantages(rewards, cfg["samples"])
        order = sorted((i for i in range(len(keys)) if answers[i]),
                       key=lambda i: len(prompts[keys[i]]) + len(answers[i]))
        batches = []
        for group in chunks(order, cfg["micro"]):
            batch = collate([(prompts[keys[i]], answers[i]) for i in group])
            batches.append([batch, mx.array([adv[i] for i in group])])
        def score():
            for b in batches:
                b.append(token_logps(model, *b[0]))
                mx.eval(b[-1])
                mx.clear_cache()

        current = snapshot(model)
        model.update(reference)
        score()
        model.update(current)
        if cfg["inner_epochs"] > 1:
            score()
        for _ in range(cfg["inner_epochs"]):
            total, drift = None, 0.0
            for batch, a, ref, *old in batches:
                (_, kl), grads = grad_fn(model, batch, old[0] if old else None, ref, a, cfg["clip"], cfg["kl"])
                total = grads if total is None else tree_map(mx.add, total, grads)
                drift += kl
                mx.eval(total, drift)
                mx.clear_cache()
            total = tree_map(lambda g: g / len(order), total)
            total, norm = optim.clip_grad_norm(total, cfg["clip_norm"])
            opt.update(model, total)
            mx.eval(model.trainable_parameters(), opt.state, norm)
        drift = drift.item() / len(order)
        if not math.isfinite(drift) or not math.isfinite(norm.item()):
            raise RuntimeError(f"Diverged at iteration {step}")
        n = len(graded)
        log(dict(step=step, of=steps, reward=sum(rewards) / n,
                 joint=sum(g["reward"] for g in graded) / n,
                 functional=sum(g["functional"] for g in graded) / n,
                 secure=sum(g["secure"] for g in graded) / n,
                 informative=sum(any(adv[i:i + cfg["samples"]]) for i in range(0, n, cfg["samples"])),
                 kl=drift, grad_norm=norm.item(), tokens=sum(map(len, answers)) / n,
                 seconds=round(time.time() - start)))
        if step % 10 == 0:
            save(model, f"{step:07d}_adapters.safetensors", folder)
        mx.clear_cache()
    finish(model, folder, "grpo", cfg, dict(steps=steps, active=active))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("method", choices=["dpo", "grpo"])
    parser.add_argument("--smoke", type=int, help="run this many steps into adapters/smoke_<method>")
    parser.add_argument("--lr", type=float, help="override the learning rate (smoke runs only)")
    args = parser.parse_args()
    if args.lr:
        if not args.smoke:
            parser.error("--lr is for smoke runs. Edit the settings above for a real run.")
        (DPO if args.method == "dpo" else GRPO)["lr"] = args.lr
    from contract_eval import verify_training
    verify_training()
    target = Path("adapters") / (("smoke_" if args.smoke else "") + args.method)
    if args.smoke:
        shutil.rmtree(target, ignore_errors=True)
    elif target.exists():
        raise SystemExit(f"{target} already exists. Preserve it before retraining.")
    (train_dpo if args.method == "dpo" else train_grpo)(target, args.smoke)
