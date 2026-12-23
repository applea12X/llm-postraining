"""Check the archived local comparisons and export counts only. Never sample or grade."""
import csv
import json
from collections import defaultdict
from pathlib import Path

from grader.grade import read_jsonl
from . import capability as cap, data
from .compare import verify_arm
from .policy import METHODS, SEEDS, TEST_N, scores

METRICS = ("functional", "secure", "error_handling", "joint")


def counts():
    tasks, *_ = data.load()
    for label in (*cap.LABELS, *METHODS):
        for seed in SEEDS:
            step = ""
            if label in METHODS:
                _, meta = verify_arm(label, seed, tasks)
                step = meta["kept_step"]
                path = data.RESULTS / "comparison" / f"{label}_{seed}.jsonl"
                expected = dict(cap.protocol("contracts", seed), method=label, step=step,
                                weights=meta["weights"], sha256=data.digest(path))
                if json.loads(path.with_suffix(".json").read_text()) != expected:
                    raise ValueError(f"Incompatible {label} seed {seed}")
                rows = read_jsonl(path)
                scores(rows, tasks, "test", TEST_N)
            else:
                rows, _ = cap.read_run(label, seed, tasks)
                if label == "contracts":
                    step = 0
            groups = defaultdict(list)
            for row in rows:
                groups[tasks[row["task_id"]]["family"]].append(row)
            for family, group in sorted(groups.items()):
                yield (label, seed, step, family, len(group),
                       *(sum(int(x[k]) for x in group) for k in METRICS))


def export():
    if (data.WEIGHTS, data.OLD_HASH) != data.source_pins(data.PUBLISHED):
        raise ValueError("Only the published source profile can update the public archive")
    rows = list(counts())
    sensitivity = json.loads((cap.OUT / "sensitivity.json").read_text())
    diagnostic = []
    for label in cap.LABELS:
        record = sensitivity[label]
        total = 0
        for family, rate in sorted(record["families"].items()):
            n = sum(row[4] for row in rows if row[0] == label and row[3] == family)
            passed = round(n * rate)
            if not n or passed / n != rate:
                raise ValueError("Invalid diagnostic rate")
            diagnostic.append((label, family, n, passed))
            total += passed
        primary = sum(row[-1] for row in rows if row[0] == label)
        if total != record["joint"] or total - primary != record["additional"]:
            raise ValueError("Mismatched sensitivity results")
    out = Path("reports")
    out.mkdir(exist_ok=True)
    for name, header, records in [
        ("families", ("condition", "seed", "step", "family", "n", *METRICS), rows),
        ("sensitivity", ("condition", "family", "n", "joint_without_true"), diagnostic),
    ]:
        with (out / f"{name}.csv").open("w", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(records)


if __name__ == "__main__":
    export()
