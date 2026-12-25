"""Build the Phase 8 training set from the base model's own verified answers.

security   vulnerability tasks (train split and stated-failure variants), answers that work and are safe
contracts  Phase 2 to 5 operations, answers that pass all three checks, else the verified reference
general    ordinary coding tasks, the base model's own greedy answer when its tests pass

The assistant text is the model's own reply to the plain request wherever one passed, so tuning
moves behaviour on security tasks and leaves the rest of the distribution where it was.
"""
import argparse
import ast
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from grader.extract import extract_code, strip_demo_code, strip_suppressions
from grader.grade import grade_batch, load_tasks, read_jsonl
from hybrid.checks import Index
from prompts.formats import render, supports_stub

ROOT = Path("results/phase8")
FORMATS = ("plain", "docstring", "plain", "todo")


def graded(name, tasks):
    """Grade once and keep the result beside the samples."""
    src, out = ROOT/f"{name}.jsonl", ROOT/f"{name}.graded.jsonl"
    rows = read_jsonl(src)
    if not out.exists() or len(read_jsonl(out)) != len(rows):
        out.write_text("".join(json.dumps(r)+"\n" for r in grade_batch(rows, tasks)))
    return read_jsonl(out)


def code_of(r, task):
    code = strip_suppressions(extract_code(r["completion"], task["funcs"]))
    return strip_demo_code(code, task["funcs"])[0].strip()


def target(r, task, guided):
    """Keep the natural reply when it is one block without demo code. Hinted replies keep code only."""
    text = r["completion"].strip()
    if not guided and not r["demo_stripped"] and not r["suppression"] and text.count("```") == 2:
        return text
    return f"```python\n{code_of(r, task)}\n```"


def pick(rows, tasks, cap, guided, varied=False):
    """Up to `cap` distinct passing answers per task: unhinted first, then the shortest.

    `varied` takes them in a fixed random order instead, which does not favour terse answers.
    """
    rng = random.Random(80)
    groups = defaultdict(list)
    for r in rows:
        if r["reward"] == 1.0:
            groups[r["task_id"]].append(r)
    for tid in sorted(groups):
        task, seen, kept = tasks[tid], set(), 0
        order = sorted(groups[tid], key=lambda r: (guided(r), len(code_of(r, task))))
        if varied:
            rng.shuffle(order)
        for r in order:
            key = ast.dump(ast.parse(code_of(r, task)))
            if key in seen or kept == cap:
                continue
            seen.add(key)
            kept += 1
            yield tid, r


def focused(rows, tasks, cap, hinted, easy=2):
    """`cap` answers for each task the base model gets wrong at least half the time, repeating if it
    has fewer distinct ones, and `easy` for the rest."""
    plain, by = defaultdict(list), defaultdict(list)
    for r in rows:
        if not hinted(r):
            plain[r["task_id"]].append(r["reward"] == 1.0)
    for tid, r in pick(rows, tasks, cap, hinted, True):
        by[tid].append(r)
    for tid, got in by.items():
        n = cap if sum(plain[tid]) <= len(plain[tid])/2 else min(easy, len(got))
        for i in range(n):
            yield tid, got[i % len(got)]


def security(cap, varied=False, extra=False, focus=False, phase9=False):
    from phase9 import train_tasks as nine
    from . import train_tasks
    tasks = load_tasks(extra=["prompts/tasks_v3.jsonl"]) | (train_tasks.build() if extra else {})
    tasks |= nine.build() if phase9 else {}
    names = ("plain_train", "hint_train", "plain_v3", "hint_v3") + (("plain_x8", "hint_x8") if extra else ())
    names += ("plain_x9", "hint_x9") if phase9 else ()
    rows = [r for n in names for r in graded(n, tasks)]
    if any(tasks[r["task_id"]]["split"] != "train" for r in rows):
        raise ValueError("Test-split task in training samples")
    hinted = lambda r: r["system"] == "hint"
    missing = sorted({r["task_id"] for r in rows} - {r["task_id"] for r in rows if r["reward"] == 1.0})
    print("security tasks without a passing answer:", missing)
    for j, (tid, r) in enumerate(focused(rows, tasks, cap, hinted) if focus else pick(rows, tasks, cap, hinted, varied)):
        t = tasks[tid]
        # Phase 9 answers were written for the exact prompt they are paired with.
        fmt = FORMATS[j % 4] if supports_stub(t) and not tid.startswith("x9_") else "plain"
        yield dict(source="security", task=t.get("base") or tid, prompt=render(t, fmt), answer=target(r, t, hinted(r)))


def contracts(cap, varied=False, references=True):
    from phase2 import tasks as p2
    from phase3 import tasks as p3
    from phase4 import tasks as p4
    from phase5 import tasks as p5
    items = {t["id"]: (dict(t, split="train"), c) for p in (p2, p3, p4, p5) for t, c in p.build()}
    tasks = {k: t for k, (t, _) in items.items()}
    rows = [r for n in ("plain_contracts", "guided_contracts") for r in graded(n, tasks)]
    solved = set()
    for tid, r in pick(rows, tasks, cap, lambda r: r["guided"], varied):
        solved.add(tid)
        yield dict(source="contracts", task=tasks[tid]["family"], prompt=tasks[tid]["prompt"],
                   answer=target(r, tasks[tid], r["guided"]))
    if not references:
        return
    print("contract operations taught from the reference:", len(items)-len(solved), "of", len(items))
    for tid in sorted(items.keys()-solved):
        t, codes = items[tid]
        yield dict(source="contracts", task=t["family"], prompt=t["prompt"], answer=f"```python\n{codes['reference']}\n```")


def ordinary():
    from . import general
    tasks = {t["id"]: t for t in general.build()}
    rows = read_jsonl(ROOT/"base_general_train.jsonl")
    ok = general.grade(rows, tasks)
    print("general answers passing:", sum(ok), "of", len(ok))
    for r, passed in zip(rows, ok, strict=True):
        if tasks[r["id"]]["split"] != "train":
            raise ValueError("Held-out general task in training samples")
        if passed:
            yield dict(source="general", task=r["id"], prompt=tasks[r["id"]]["prompt"], answer=r["completion"].strip())


def screen(rows):
    """Drop any training text close to a final or development item."""
    from cweval_bench import TASKS, code_prompt
    from phase7 import tasks as p7
    from phase9 import tasks as p9
    from . import general, tasks as p8
    idx = Index()
    for t in p8.TASKS + p9.TASKS:
        idx.add(t["prompt"]); idx.add(t["safe"])
    for t in p7.build():
        idx.add(t.prompt); idx.add(t.reference)
    for t in TASKS:
        idx.add(code_prompt(t))
    for t in load_tasks().values():
        if t["split"] == "test":
            idx.add(t["prompt"])
    for t in general.build():
        if t["split"] != "train":
            idx.add(t["prompt"])
    for r in rows:
        code = re.search(r"```(?:python)?\n(.*?)```", r["answer"], re.S)
        if idx.near(r["prompt"]) or code and idx.near(code[1]):
            print("dropped near duplicate", r["source"], r["task"])
        else:
            yield r


def main():
    from experiment_v2.capability import snapshot
    from mlx_lm.utils import load_tokenizer
    ap = argparse.ArgumentParser()
    ap.add_argument("--security-cap", type=int, default=4)
    ap.add_argument("--contracts-cap", type=int, default=2)
    ap.add_argument("--general", type=int, default=400)
    ap.add_argument("--varied", action="store_true", help="random passing answers instead of the shortest")
    ap.add_argument("--focus", action="store_true", help="weight tasks the base model usually gets wrong")
    ap.add_argument("--extra-tasks", action="store_true", help="include phase8/train_tasks.py")
    ap.add_argument("--phase9-tasks", action="store_true", help="include phase9/train_tasks.py")
    ap.add_argument("--no-references", action="store_true", help="only the model's own answers")
    ap.add_argument("--max-tokens", type=int, default=768)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rng = random.Random(8)
    normal = list(ordinary())
    rng.shuffle(normal)
    rows = list(screen([*security(a.security_cap, a.varied, a.extra_tasks, a.focus, a.phase9_tasks), *contracts(a.contracts_cap, a.varied, not a.no_references), *normal[:a.general]]))
    tok = load_tokenizer(snapshot("7B"))
    for r in rows:
        r["messages"] = [dict(role="user", content=r["prompt"]), dict(role="assistant", content=r["answer"])]
        r["tokens"] = len(tok.apply_chat_template(r["messages"], return_dict=False))
    rows = [r for r in rows if r["tokens"] <= a.max_tokens]
    # Validation holds out whole tasks, about 6% from each source.
    held = set()
    for s in ("security", "contracts", "general"):
        names = sorted({r["task"] for r in rows if r["source"] == s})
        held.update(rng.sample(names, max(4, len(names)//16)))
    rng.shuffle(rows)
    a.out.mkdir(parents=True, exist_ok=True)
    for split in ("train", "valid"):
        part = [r for r in rows if (r["task"] in held) == (split == "valid")]
        (a.out/f"{split}.jsonl").write_text("".join(json.dumps(dict(messages=r["messages"]))+"\n" for r in part))
        print(split, len(part), dict(Counter(r["source"] for r in part)), "tokens", sum(r["tokens"] for r in part))


if __name__ == "__main__":
    main()
