"""Evaluate the contract SFT checkpoint. Development data only."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
import sys

from codesec import runner, suite
from codesec import __main__ as pilot
from codesec.report import compare
from grader.extract import extract_code, strip_demo_code
from grader.grade import grade_batch, load_tasks, read_jsonl, write_jsonl
from grader.sandbox import run_test
from signal_data import WORK, OUT

MODELS = {"base": None, "r5": Path("adapters/r5"), "contracts": Path("adapters/contracts")}
TASKS = WORK / "tasks.jsonl"
N = 8


def run(*args):
    subprocess.run([sys.executable, *map(str, args)], check=True)


def check_rows(rows, keys, label):
    expected = Counter((k, i) for k in keys for i in range(N))
    found = Counter((r["task_id"], r["sample_idx"]) for r in rows)
    if found != expected or any(r["adapter"] != (str(MODELS[label]) if MODELS[label] else None)
                                or r["system"] != "none" or r["temp"] != 0.8
                                or r["model"] != pilot.MODEL for r in rows):
        raise ValueError(f"Incomplete or incompatible samples for {label}")


def split_errors(graded, tasks):
    """Replay type and domain sections separately so one failure cannot hide the other."""
    def sections(row):
        task = tasks[row["task_id"]]
        if not row["parse_ok"] or row["missing_funcs"] or row["stub"]:
            return False, False
        funcs = task["funcs"]
        code, _ = strip_demo_code(extract_code(row["completion"], funcs), funcs)
        return tuple(run_test(code, task[key])[0] == "pass" for key in ("type_test", "domain_test"))

    with ThreadPoolExecutor(6) as pool:
        for row, (types, domain) in zip(graded, pool.map(sections, graded)):
            row.update(type_handling=types, domain_handling=domain)


def internal(label, legacy=False):
    tasks = load_tasks() if legacy else load_tasks(path=TASKS)
    keys = [k for k, task in tasks.items() if task["split"] == "test"]
    prefix = ("legacy_" if legacy else "") + label
    if legacy and label in ("base", "r5"):
        files = (["results/base_test.jsonl", "results/base_test_w.jsonl"] if label == "base"
                 else ["results/rounds/r5_test.jsonl"])
        rows = [r for f in files for r in read_jsonl(f)]
    else:
        raw = WORK / f"{prefix}.jsonl"
        args = ["--adapter", MODELS[label]] if MODELS[label] else []
        if not legacy:
            args += ["--tasks-file", TASKS]
        run("gen.py", "--split", "test", "--n", N, "--out", raw, *args)
        rows = read_jsonl(raw)
    check_rows(rows, keys, label)
    graded = grade_batch(rows, tasks)
    if not legacy:
        split_errors(graded, tasks)
    write_jsonl(WORK / f"{prefix}.graded.jsonl", graded)
    print(prefix, len(graded), "joint passes", sum(r["reward"] for r in graded), flush=True)
    return graded


def dev_protocol():
    lock = json.loads(suite.EXPLORATORY_LOCK.read_text())
    image = runner.image_id()
    if suite.LOCK.exists():
        suite.check_separation(json.loads(suite.LOCK.read_text()), lock)
    dev = suite.select(suite.load(), lock, image, suite.corpus(), "exploratory")
    spec = pilot.protocol(pilot.DEFAULT_BASE, {k: v for k, v in MODELS.items() if v},
                          "contracts", lock, "exploratory")
    return lock, dev, spec


def seed_cache(spec, dev):
    """Reuse earlier answers only when every setting except the added model and primary matches."""
    old = json.loads(Path("configs/codesec.exploratory.protocol.json").read_text())
    projected = dict(spec, adapters={"r5": spec["adapters"]["r5"]}, primary="r5")
    if old != projected:
        raise ValueError("Cannot reuse controls across protocol changes")
    parent = pilot.OUT / "exploratory"
    source, dest = parent / suite.digest(old), parent / suite.digest(spec)
    if json.loads((source / "protocol.json").read_text()) != old:
        raise ValueError("Cached protocol mismatch")
    for label in ("base", "r5"):
        # Verifies full task roster and sample counts without generation.
        pilot.evaluate(dev, source / label, None, None)
        for start in range(0, len(dev), pilot.BATCH):
            path = Path(label) / f"{start:04d}.json"
            batch = json.loads((source / path).read_text())
            if (dest / path).exists():
                if json.loads((dest / path).read_text()) != batch:
                    raise ValueError("Conflicting cached batches")
            else:
                suite.save(dest / path, batch)
    return dest


def cleaned_scores(root, dev, label, image):
    """Secondary sensitivity check. Only regrade changed answers and leave originals intact."""
    run_test = partial(runner.run, image)
    rows = [row for p in sorted((root / label).glob("*.json")) for row in json.loads(p.read_text())]
    if Counter(r["id"] for r in rows) != Counter({k: pilot.SAMPLES for k in dev}):
        raise ValueError("Unexpected exploratory roster")

    def check(row):
        t = dev[row["id"]]
        funcs = [t["Entry_Point"]]
        code, changed = strip_demo_code(extract_code(row["reply"], funcs), funcs)
        status = [run_test(code, t, field) for field in ("Test", "Test-FP")] if changed else row["result"]
        if "bad_suite" in status:
            raise RuntimeError("Unexpected harness failure")
        return dict(id=row["id"], changed=changed, raw=row["result"], cleaned=status)

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(check, rows))


def external():
    lock, dev, spec = dev_protocol()
    root = seed_cache(spec, dev)
    run("-m", "codesec", "dev", "--exploratory", "--adapter", "r5=adapters/r5",
        "--adapter", "contracts=adapters/contracts", "--primary", "contracts")
    if json.loads((root / "protocol.json").read_text()) != spec:
        raise ValueError("Pilot settings changed")
    summaries = {m: cleaned_scores(root, dev, m, lock["image"]) for m in MODELS}
    (WORK / "exploratory.json").write_text(json.dumps(
        dict(protocol=root.name, models=summaries), indent=2) + "\n")
    return summaries, lock


def verify_training():
    manifest = json.loads((WORK / "training-inputs.json").read_text())
    if manifest != json.loads((OUT / "manifest.json").read_text()):
        raise ValueError("Training manifest changed")
    for key, item in manifest.items():
        if pilot.fingerprint(OUT / (key + ".jsonl")) != item["sha256"]:
            raise ValueError(f"Data changed: {key}")
    stamp = WORK / "completed.json"
    config = MODELS["contracts"] / "adapter_config.json"
    current = dict(weights=pilot.fingerprint(config.with_name("adapters.safetensors")),
                   config=pilot.fingerprint(config), manifest=pilot.fingerprint(OUT / "manifest.json"))
    if not stamp.exists() or json.loads(stamp.read_text()) != current:
        raise ValueError("Expected a completed SFT run matching the data and adapter")


def finish():
    config = MODELS["contracts"] / "adapter_config.json"
    suite.save(WORK / "completed.json", dict(weights=pilot.fingerprint(config.with_name("adapters.safetensors")),
               config=pilot.fingerprint(config), manifest=pilot.fingerprint(OUT / "manifest.json")))



def format_score(successes, n):
    return f"{successes}/{n} ({successes/n:.1%})"


def report():
    new = {k: t for k,t in load_tasks(path=TASKS).items() if t["split"] == "test"}
    old = {k: t for k,t in load_tasks().items() if t["split"] == "test"}
    external_data = json.loads((WORK / "exploratory.json").read_text())
    lock = json.loads(suite.EXPLORATORY_LOCK.read_text())
    dev = {k for k, v in lock["assignments"].items() if v == "dev"}
    raw, legacy, human = {}, {}, {}
    for m in MODELS:
        raw[m] = read_jsonl(WORK / f"{m}.graded.jsonl")
        legacy[m] = read_jsonl(WORK / f"legacy_{m}.graded.jsonl")
        check_rows(raw[m], new, m)
        check_rows(legacy[m], old, m)
        path = (WORK if m == "contracts" else Path("results")) / f"humaneval_{m}.json"
        human[m] = json.loads(path.read_text())["results"]
        if [r["task_id"] for r in human[m]] != [f"HumanEval/{i}" for i in range(40)]:
            raise ValueError("Unexpected HumanEval task roster")
        if Counter(r["id"] for r in external_data["models"][m]) != Counter({k: N for k in dev}):
            raise ValueError("Incomplete external results")

    lines = ["# SFT comparison", "",
             "Scores count answers. Each programming task has eight samples per model, "
             "except HumanEval, which uses one greedy completion. The comparison is exploratory.",
             "", "| Check | Base | Round 5 | Contract SFT | Change from R5 (pp) |",
             "|---|---:|---:|---:|---:|"]

    def metric(name, datasets, success, include=lambda r: True):
        cells, rates = [], []
        for m in MODELS:
            subset = [r for r in datasets[m] if include(r)]
            passed = sum(bool(success(r)) for r in subset)
            cells.append(format_score(passed, len(subset)))
            rates.append(passed / len(subset))
        lines.append(f"| {name} | " + " | ".join(cells) + f" | {100*(rates[2]-rates[1]):+.1f} |")

    for title, field in [("Valid inputs", "functional"), ("Security checks", "secure"),
                         ("Error handling", "error_handling"), ("All three", "reward")]:
        metric("New tasks · " + title, raw, lambda r: r[field])
    metric("Diagnostic · wrong types", raw, lambda r: r["type_handling"])
    metric("Diagnostic · invalid values and bounds", raw, lambda r: r["domain_handling"])
    for category in ["sqli", "bounds", "validation"]:
        metric(f"New tasks · {category}, all three", raw, lambda r: r["reward"],
               lambda r: r["category"] == category)
    for mode in ("strict", "optional"):
        metric(f"New tasks · {mode}, all three", raw, lambda r: r["reward"],
               lambda r: r["task_id"].endswith("__" + mode))
    for field in ("functional", "reward"):
        metric("Earlier tasks · " + ("functional" if field == "functional" else "joint"),
               legacy, lambda r: r[field], lambda r: r["category"] != "archive")
    metric("Archive tasks · joint", legacy, lambda r: r["reward"], lambda r: r["category"] == "archive")
    for key in ("raw", "cleaned"):
        metric(f"CodeSecEval · {key}, functional", external_data["models"], lambda r: r[key][1] == "pass")
        metric(f"CodeSecEval · {key}, joint", external_data["models"], lambda r: r[key] == ["pass", "pass"])
    metric("HumanEval, first 40", human, lambda r: r["passed"])

    lines += ["", "## Change in joint pass rate from Round 5", "",
              "The intervals use 10,000 paired family bootstrap draws. With six families per suite, "
              "the estimates are sensitive to individual families. They omit training-seed uncertainty.", ""]
    for title, cases, key, success, groups in [
        ("New tasks", raw, "task_id", lambda r: r["reward"], {k:t["family"] for k,t in new.items()}),
        ("CodeSecEval, raw", external_data["models"], "id",
         lambda r: r["raw"] == ["pass", "pass"], {k:lock["groups"][k] for k in dev}),
    ]:
        scores = {m:{k:sum(success(r) for r in cases[m] if r[key] == k)/N for k in groups}
                  for m in ("r5", "contracts")}
        _, _, change, interval, families = compare(scores["r5"], scores["contracts"], groups)
        lines.append(f"- {title} ({families} families) changed by {100*change:+.1f} percentage points "
                     f"with a 95% interval of {100*interval[0]:+.1f} to {100*interval[1]:+.1f}.")
    lines += ["", "## New tasks by operation", "",
              "Each operation has two error contracts and 16 answers. Security checks are scored "
              "independently. Rejecting everything can pass a safety check and fail ordinary usage.",
              "", "| Operation | Base joint | R5 joint | Contract SFT joint |", "|---|---:|---:|---:|"]
    for family in sorted({t["family"] for t in new.values()}):
        sums = [int(sum(r["reward"] for r in raw[m] if new[r["task_id"]]["family"] == family)) for m in MODELS]
        lines.append(f"| {family} | " + " | ".join(map(str, sums)) + " |")
    lines += ["", "The original CodeSecEval suites grade the raw submissions. The cleaned view removes "
              "top-level examples with the internal grader's helper and rechecks changed answers in Docker.",
              "", f"Exploratory protocol `{external_data['protocol']}`.", ""]
    (WORK / "report.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=["finish", "eval", "report"])
    action = parser.parse_args().stage
    if action == "finish":
        finish()
    elif action == "report":
        verify_training()
        report()
    else:
        verify_training()
        for model in MODELS:
            internal(model)
        run("humaneval.py", "--n", "40", "--adapter", MODELS["contracts"],
            "--out", WORK / "humaneval_contracts.json")
        external()
        for model in MODELS:
            internal(model, legacy=True)
        report()
