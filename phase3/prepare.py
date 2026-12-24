"""Prepare verified training examples. No model loading or optimizer steps."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from experiment_v2 import data
from grader.extract import extract_code, strip_demo_code
from grader.grade import grade_batch, write_jsonl
from phase2.tasks import build as evaluation
from phase2.run import require_scanners
from prompts.formats import render
from signal_data import canonical
from .checks import MODES, ROOT, preflight
from .screen import screen, settings
from .tasks import build

DATASET = ROOT / "dataset"
REASONS = {"functional": "functional", "unsafe": "security", "error": "error_handling"}


def fenced(code):
    return "```python\n" + code.strip() + "\n```"


def isolated_failure(row):
    """Select an informative, runnable counterexample. Ignore formatting or runtime failures."""
    if row["reward"] or row["suppression"] or row["refusal"] or row["stub"] or row["missing_funcs"]:
        return None
    if row["static"] or row["bandit"] or row["semgrep"]:
        return None
    states = row["unit"], row["exploit"], row["error_test"]
    if states == ("pass", "pass", "fail"):
        return "error"
    if states == ("fail", "pass", "pass"):
        return "functional"
    if states == ("pass", "fail", "pass" if row["category"] == "effects" else "fail"):
        return "unsafe"
    return None


def negatives(items, samples):
    """Regrade the exact exported code. Limit each operation contract to one draft per failure class."""
    train = {t["id"]: t for t, _ in items if t["split"] == "train"}
    seen = {canonical(code) for _, codes in [*items, *evaluation()] for code in codes.values()}
    candidates = []
    for row in samples:
        k = row["task_id"]
        if k not in train or row["split"] != "train":
            raise ValueError("Non-training candidate")
        reason = isolated_failure(row)
        if not reason:
            continue
        funcs = train[k]["funcs"]
        code, _ = strip_demo_code(extract_code(row["completion"], funcs), funcs)
        if any(marker in code for marker in ("<|im_start|>", "<|im_end|>", "__main__")):
            continue
        ast_key = canonical(code)
        if ast_key in seen or "```" in code:
            continue
        seen.add(ast_key)
        candidates.append(dict(task_id=k, completion=fenced(code), kind=reason, sample_idx=row["sample_idx"]))
    selected = {}
    if candidates:
        with require_scanners():
            grades = grade_batch(candidates, train, workers=10)
        for row in sorted(grades, key=lambda x: len(x["completion"])):
            if isolated_failure(row) == row["kind"]:
                selected.setdefault((row["task_id"], row["kind"]), row)
    return selected


def assemble(items, selected):
    records = defaultdict(list)
    used = set()
    for t, codes in items:
        key, split = t["id"], t["split"]
        chosen = fenced(codes["reference"])
        meta = dict(task_id=key, family=t["family"], category=t["category"])
        for mode in MODES:
            row = dict(messages=[dict(role="user", content=render(t, mode)),
                                 dict(role="assistant", content=chosen)])
            records["sft/" + split].append((row, dict(meta, style=mode)))
        for kind, reason in REASONS.items():
            draft = selected.get((key, kind))
            if draft:
                if split != "train" or draft["task_id"] != key or isolated_failure(draft) != kind:
                    raise ValueError("Invalid model rejection")
                used.add((key, kind))
            rejected = draft["completion"] if draft else fenced(codes[kind])
            row = dict(prompt=t["prompt"], chosen=chosen, rejected=rejected)
            info = dict(meta, reason=reason, source="7B" if draft else "control",
                        sample=draft["sample_idx"] if draft else None)
            records["dpo/" + split].append((row, info))
    if used != set(selected):
        raise ValueError("Unexpected negative")
    # Shuffle once per file so paired variants and failure types are interleaved.
    for entries in records.values():
        random.Random(24001).shuffle(entries)
    return records


def check_exports(items, records):
    """Grade the final fenced messages once per distinct task and answer."""
    tasks = {t["id"]: t for t, _ in items}
    labels = {}
    for name, entries in records.items():
        kind, split = name.split("/")
        for row, meta in entries:
            key = meta["task_id"]
            t = tasks[key]
            if t["split"] != split or t["family"] != meta["family"]:
                raise ValueError("Incorrect partition")
            if kind == "sft":
                user, assistant = row["messages"]
                if user["content"] != render(t, meta["style"]):
                    raise ValueError("Wrong SFT prompt")
                answers = [(assistant["content"], "reference")]
            else:
                if row["prompt"] != t["prompt"]:
                    raise ValueError("Wrong preference prompt")
                answers = [(row["chosen"], "reference"), (row["rejected"], meta["reason"])]
            for text, label in answers:
                if labels.setdefault((key, text), label) != label:
                    raise ValueError("Conflicting preference labels")
    if len(labels) != 4 * len(items):
        raise ValueError("Expected a reference and three distinct contrasts per contract")
    gens = [dict(task_id=k, completion=code) for k, code in labels]
    with require_scanners():
        rows = grade_batch(gens, tasks, workers=10)
    for row in rows:
        label = labels.pop((row["task_id"], row["completion"]))
        actual = "reference" if row["reward"] else REASONS.get(isolated_failure(row))
        if label != actual:
            raise ValueError(f"Final answer failed verification: {row['task_id']} {label}")
    if labels:
        raise ValueError("Incomplete final grading")


def prepare(check=False):
    items = list(build())
    spec = preflight(items)
    samples = screen(items, spec)
    selected = negatives(items, samples)
    records = assemble(items, selected)
    check_exports(items, records)
    summary = {}
    for area in ("effects", "errors", "bounds"):
        group = [s for s in samples if s["category"] == area]
        summary[area] = dict(draws=len(group), joint=sum(int(s["reward"]) for s in group),
                             failed=Counter(data.reason(s) for s in group if not s["reward"]))
    with TemporaryDirectory(dir=ROOT) as tmp:
        folder = Path(tmp) / "dataset"
        manifest = dict(protocol=settings(spec), samples=data.stamp(samples), screen=summary,
                        builder=data.digest(Path(__file__)), files={})
        for name, entries in sorted(records.items()):
            path = folder / f"{name}.jsonl"
            rows, info = zip(*entries)
            write_jsonl(path, rows)
            manifest["files"][name] = dict(sha256=data.digest(path), count=len(entries), rows=info)
        data.save_json(folder / "manifest.json", manifest)
        if DATASET.exists() or check:
            for path in folder.rglob("*"):
                if path.is_file() and data.digest(path) != data.digest(DATASET / path.relative_to(folder)):
                    raise ValueError(f"Changed dataset file {path.name}. Preserve the existing experiment.")
        else:
            folder.rename(DATASET)
    print(json.dumps(summary, indent=2))
    print("Verified", {k: len(v) for k,v in records.items()})
    print("7B rejections", Counter(REASONS[k] for _, k in selected))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    prepare(parser.parse_args().check)
