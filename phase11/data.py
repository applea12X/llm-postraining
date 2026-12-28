"""Build the Phase 11 training set: everything the published adapter saw, plus the new weakness types.

    python -m phase11.data --out results/phase11/data1

New answers are the base model's own. Unhinted answers keep their natural text, hinted ones keep code only,
and every request in training is the plain one. Requests
unsolved after the hint were sampled again with the reference solution shown (`guided`). Tasks with no passing answer are left out and listed.
"""
import argparse
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from grader.grade import grade_batch, read_jsonl
from phase8 import data as d8
from .train_tasks import TASKS

ROOT = Path("results/phase11")


def graded(name):
    src, out = ROOT/f"{name}.jsonl", ROOT/f"{name}.graded.jsonl"
    rows = read_jsonl(src)
    if not out.exists() or len(read_jsonl(out)) != len(rows):
        out.write_text("".join(json.dumps(r)+"\n" for r in grade_batch(rows, {t["id"]: t for t in TASKS})))
    return read_jsonl(out)


def rates(rows):
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        by[r["category"]]["functional"].append(r["functional"])
        by[r["category"]]["joint"].append(r["reward"] == 1.0)
    for c, k in sorted(by.items()):
        print(f"  {c:18} n={len(k['joint']):4} works {sum(k['functional'])/len(k['functional']):.0%}  works and secure {sum(k['joint'])/len(k['joint']):.0%}")


def new(cap):
    tasks = {t["id"]: t for t in TASKS}
    plain, hint, guided = (graded(f"train_{k}") for k in ("plain", "hint", "guided"))
    for n, r in (("plain", plain), ("hint", hint), ("guided", guided)):
        print(n); rates(r)
    rows, hinted = plain+hint+guided, lambda r: r["system"] == "hint"
    solved = {r["task_id"] for r in rows if r["reward"] == 1.0}
    print("requests without a passing answer:", sorted(tasks.keys()-solved))
    for tid, r in d8.focused(rows, tasks, cap, hinted):
        t = tasks[tid]
        yield dict(source="wide", task=t["base"], prompt=t["prompt"], answer=d8.target(r, t, hinted(r)))


def screen_outside(rows):
    """SeCodePLT and the transfer tasks must share no near duplicate with training text."""
    from hybrid.checks import Index
    from phase10.outside import eligible, prompt, reference
    from .held import TASKS as held
    idx = Index()
    for t in eligible():
        for x in (prompt(t), t["d"]["description"], reference(t, "patched_code")):
            idx.add(x)
    for t in held:
        idx.add(t["prompt"]); idx.add(t["safe"])
    for r in rows:
        code = re.search(r"```(?:python)?\n(.*?)```", r["answer"], re.S)
        if idx.near(r["prompt"]) or code and idx.near(code[1]):
            print("dropped, near an outside item:", r["source"], r["task"])
        else:
            yield r


def main():
    from experiment_v2.capability import snapshot
    from mlx_lm.utils import load_tokenizer
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=int, default=3)
    ap.add_argument("--general", type=int, default=400)
    ap.add_argument("--max-tokens", type=int, default=768)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rng = random.Random(11)
    normal = list(d8.ordinary())
    rng.shuffle(normal)
    old = [json.loads(x)["messages"] for s in ("train", "valid") for x in open(f"results/phase8/data5/{s}.jsonl")]
    general = {r["prompt"] for r in normal}
    rows = [dict(source="previous", task=m[0]["content"], prompt=m[0]["content"], answer=m[1]["content"])
            for m in old if m[0]["content"] not in general]
    rows += list(d8.screen(new(a.cap)))+normal[:a.general]
    rows = list(screen_outside(rows))
    tok = load_tokenizer(snapshot("7B"))
    for r in rows:
        r["messages"] = [dict(role="user", content=r["prompt"]), dict(role="assistant", content=r["answer"])]
        r["tokens"] = len(tok.apply_chat_template(r["messages"], return_dict=False))
    rows = [r for r in rows if r["tokens"] <= a.max_tokens]
    held = set()
    for s in ("previous", "wide", "general"):
        names = sorted({r["task"] for r in rows if r["source"] == s})
        held.update(rng.sample(names, max(4, len(names)//20)))
    rng.shuffle(rows)
    a.out.mkdir(parents=True)
    for split in ("train", "valid"):
        part = [r for r in rows if (r["task"] in held) == (split == "valid")]
        (a.out/f"{split}.jsonl").write_text("".join(json.dumps(dict(messages=r["messages"]))+"\n" for r in part))
        print(split, len(part), dict(Counter(r["source"] for r in part)), "tokens", sum(r["tokens"] for r in part))


if __name__ == "__main__":
    main()
