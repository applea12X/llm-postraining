"""Build a separate SFT and preference dataset from local training tasks only."""
import ast
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import random
import re

from grader.extract import extract_code
from grader.grade import grade_batch, load_tasks, read_jsonl, write_jsonl
from prompts.formats import FORMATS, render, supports_typed

SOURCE = Path("data_rounds/r5")
OUT = Path("data_rounds/contracts")
WORK = Path("results/contracts")
LEGACY = "prompts/tasks_v3.jsonl"


def prompt_key(text):
    # R5 can add some of the solution's imports above a typed or untyped stub.
    return re.sub(r"(?ms)(```python\n).*?(?=^def )", r"\1", text)


def recover(tasks, folder):
    prompts = defaultdict(set)
    for key, task in tasks.items():
        if task["split"] == "train":
            for fmt in FORMATS:
                if not fmt.endswith("_typed") or supports_typed(task):
                    prompts[prompt_key(render(task, fmt))].add(key)
    for kind in ("sft", "dpo"):
        for split in ("train", "valid"):
            for row in read_jsonl(folder / kind / (split + ".jsonl")):
                prompt = row["messages"][0]["content"] if kind == "sft" else row["prompt"]
                ids = prompts[prompt_key(prompt)]
                if len(ids) != 1:
                    raise ValueError(f"Missing or ambiguous {kind} task: {ids}")
                yield kind, next(iter(ids)), row


def answers(kind, row):
    if kind == "sft":
        return [row["messages"][-1]["content"]]
    return [row["chosen"], row["rejected"]]


def regrade_legacy():
    tasks = load_tasks(extra=[LEGACY])
    unique = dict.fromkeys((tid, text) for kind, tid, row in recover(tasks, SOURCE)
                           for text in answers(kind, row))
    print(f"Checking {len(unique)} distinct legacy submissions", flush=True)
    gens = [dict(task_id=k, completion=c) for k, c in unique]
    graded = grade_batch(gens, tasks)
    write_jsonl(WORK / "legacy.grades.jsonl", graded)
    print(Counter((r['functional'],r['secure']) for r in graded))


def legacy_families(tasks):
    """Join original tasks, their error variants and any shared entry points."""
    parents = {k: t.get("base", k) for k, t in tasks.items() if t["split"] == "train"}

    def root(k):
        while parents[k] != k:
            k = parents[k]
        return k

    seen = {}
    for k in sorted(parents):
        for func in tasks[k]["funcs"]:
            a, b = root(k), root(seen.setdefault(func, k))
            parents[max(a, b)] = min(a, b)
    return {k: root(k) for k in parents}


def canonical(text):
    return ast.dump(ast.parse(extract_code(text)))


def make_rows(tasks, legacy, grades, new):
    """Yield kind, family, task, training record, rejection reason."""
    families = legacy_families(tasks)
    for kind, key, row in legacy:
        good, *bad = [grades[key, text] for text in answers(kind, row)]
        if not good["reward"]:
            continue
        if bad and not (bad[0]["functional"] and bad[0]["vulnerable"] and not bad[0]["reward"]):
            continue
        yield kind, families[key], key, row, ("security" if bad else None)

    for task, controls in new:
        if task["split"] == "test":
            continue
        tid, family, prompt = task["id"], task["family"], task["prompt"]
        texts = {name: f"```python\n{code}\n```" for name, code in controls.items()}
        chosen = texts["reference"]
        for user in (prompt, render(task, "docstring")):
            messages = [{"role": "user", "content": user}, {"role": "assistant", "content": chosen}]
            yield "sft", family, tid, dict(messages=messages), None
        for name in ("wrong_error", "unchecked"):
            item = dict(prompt=prompt, chosen=chosen, rejected=texts[name])
            yield "dpo", family, tid, item, ("error_handling" if name == "wrong_error" else "security")


def new_controls(new):
    tasks = {t["id"]: t for t, _ in new}
    gens = [dict(task_id=t["id"], completion=code, kind=kind)
            for t, controls in new for kind, code in controls.items()]
    return grade_batch(gens, tasks)


def check_controls(new, grades):
    expected = {(task["id"], name): code for task, controls in new for name, code in controls.items()}
    for g in grades:
        name = g["kind"]
        if (g["completion"] != expected.pop((g["task_id"], name)) or not g["functional"]
                or bool(g["reward"]) != (name == "reference")
                or g["secure"] != (name != "unchecked")
                or (name == "wrong_error" and g["error_test"] != "fail")
                or (name == "unchecked" and g["exploit"] != "fail")):
            raise ValueError(f"Invalid control: {g['task_id']} {name}")
    if expected:
        raise ValueError("Missing controls")


def assemble(records, validation):
    buckets = defaultdict(list)
    seen = set()
    features = {s: set() for s in ("train", "valid")}
    for kind, family, key, row, reason in records:
        split = "valid" if family in validation else "train"
        prompt = row["prompt"] if kind == "dpo" else row["messages"][0]["content"]
        codes = tuple(map(canonical, answers(kind, row)))
        identity = (kind, prompt, codes)
        features[split].update([("family", family), ("prompt", prompt_key(prompt))])
        features[split].update(("code", code) for code in codes)
        if identity in seen or (kind == "dpo" and codes[0] == codes[1]):
            continue
        seen.add(identity)
        buckets[kind, split].append((row, dict(family=family, task_id=key, reason=reason)))
    overlaps = features["train"] & features["valid"]
    if overlaps:
        raise ValueError(f"Split contamination: {Counter(k for k, v in overlaps)}")
    return buckets


def build(regrade=True):
    from prompts.contracts import build as contracts
    tasks = load_tasks(extra=[LEGACY])
    new = list(contracts())
    if regrade:
        regrade_legacy()
        write_jsonl(WORK / "new.grades.jsonl", new_controls(new))
    check_controls(new, read_jsonl(WORK / "new.grades.jsonl"))
    grades = {(r["task_id"], r["completion"]): r for r in read_jsonl(WORK / "legacy.grades.jsonl")}
    families = sorted(set(legacy_families(tasks).values()))
    validation = set(random.Random(6001).sample(families, round(len(families) * .1)))
    validation.update(t["family"] for t, _ in new if t["split"] == "valid")
    records = make_rows(tasks, recover(tasks, SOURCE), grades, new)
    buckets = assemble(records, validation)
    manifest = {}
    for kind in ("sft", "dpo"):
        for split in ("train", "valid"):
            bucket = buckets[kind, split]
            if len(bucket) < 4:
                raise ValueError("Insufficient data")
            random.Random(6001).shuffle(bucket)
            rows, meta = zip(*bucket)
            path = OUT / kind / f"{split}.jsonl"
            write_jsonl(path, rows)
            manifest[f"{kind}/{split}"] = dict(sha256=sha256(path.read_bytes()).hexdigest(), rows=meta)
            print(kind, split, len(rows), "families", len({x["family"] for x in meta}),
                  "new", sum(x['task_id'].startswith("contract_") for x in meta),
                  Counter(x["reason"] for x in meta))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    write_jsonl(WORK / "tasks.jsonl", [t for t, _ in new])


if __name__ == "__main__":
    build()
