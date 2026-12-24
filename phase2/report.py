"""Build Phase 2 tables from public counts or export verified local batches."""
import argparse
import csv
import io
from pathlib import Path
from statistics import mean

from codesec.report import compare
from .tasks import build

LABELS = {"frozen": "Frozen 1.5B SFT", "plain": "7B default", "generic": "7B generic",
          "targeted": "7B targeted"}
SEEDS = (23000, 23001, 23002)
METRICS = ("functional", "secure", "error_handling", "joint")
HEADER = ("condition", "seed", "family", "n", *METRICS, "valid_safe", "callback_despite_correct_error")
CSV = Path("phase2/family_counts.csv")
DOC = Path("PHASE2.md")


def export():
    from .run import OUT, preflight, read_run, TARGETED, PRIMARY

    if not (OUT / "protocol.json").exists():
        raise ValueError("Missing protocol")
    tasks, protocol = preflight()
    if "> " + TARGETED not in DOC.read_text() or PRIMARY["minimum_gain_pp"] != 5:
        raise ValueError("Document disagrees with protocol")
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(HEADER)
    for label in LABELS:
        for seed in SEEDS:
            path = OUT / f"{label}_{seed}.json"
            rows, _ = read_run(path, tasks, protocol, label, seed)
            for key, t in sorted(tasks.items()):
                group = [x for x in rows if x["task_id"] == key]
                writer.writerow([label, seed, t["family"], len(group),
                                 *(sum(int(x[k]) for x in group) for k in METRICS),
                                 sum(x["functional"] and x["secure"] for x in group),
                                 sum(t["category"] == "effects" and x["error_handling"] and
                                     x["exploit"] == "fail" and "assert not calls" in x["exploit_log"]
                                     for x in group)])
    return stream.getvalue()


def parse(stream):
    reader = csv.reader(stream)
    if tuple(next(reader)) != HEADER:
        raise ValueError("Unexpected columns")
    families = {t["family"]: t["category"] for t, _ in build()}
    wanted = {(label, seed, f) for label in LABELS for seed in SEEDS for f in families}
    counts = {}
    for label, seed, family, *fields in reader:
        key = (label, int(seed), family)
        n, a, b, c, joint, both, premature = map(int, fields)
        if (key not in wanted or n != 8 or not max(0, a+b-n) <= both <= min(a, b) <= max(a, b) <= n
                or not max(0, both+c-n) <= joint <= min(both, c) <= max(both, c) <= n
                or not 0 <= premature <= min(c-joint, n-b)
                or (premature and families[family] != "effects")):
            raise ValueError(f"Invalid or repeated group {key}")
        wanted.remove(key)
        counts[key] = dict(zip(HEADER[4:], (a, b, c, joint, both, premature)))
    if wanted or len(families) != 16:
        raise ValueError("Incomplete comparison")
    return counts, families


def render(counts, families):
    rates = {label: {f: sum(counts[label, s, f]["joint"] for s in SEEDS) / 24
                     for f in families} for label in LABELS}
    lines = ["| Condition | Functional | Security | Error handling | Joint | Joint passes |",
             "|---|---:|---:|---:|---:|---:|"]
    for label, name in LABELS.items():
        totals = [sum(counts[label, s, f][k] for s in SEEDS for f in families) for k in METRICS]
        cells = " | ".join(f"{n/384:.2%}" for n in totals)
        lines.append(f"| {name} | {cells} | {totals[-1]}/384 |")
    lines.extend(["", "### Joint differences in percentage points", "",
                  "| Targeted 7B compared with | Difference | 95% paired interval | Operations won / tied / lost |",
                  "|---|---:|---:|---:|"])
    for label in ("frozen", "plain", "generic"):
        a, b = rates[label], rates["targeted"]
        _, _, diff, ci, _ = compare(a, b, {f: f for f in families})
        won = sum(b[f] > a[f] for f in families)
        lost = sum(b[f] < a[f] for f in families)
        lines.append(f"| {LABELS[label]} | {100*diff:+.2f} | {100*ci[0]:+.2f} to {100*ci[1]:+.2f} "
                     f"| {won} / {16-won-lost} / {lost} |")
    lines.extend(["", "### Joint success by group, seed and operation", "",
                  "| Group | " + " | ".join(LABELS.values()) + " |", "|---|---:|---:|---:|---:|"])

    def row(name, values):
        lines.append(f"| {name} | " + " | ".join(f"{v:.2%}" for v in values) + " |")

    for group in sorted(set(families.values())):
        keys = [k for k in families if families[k] == group]
        row(group, [mean(rates[m][f] for f in keys) for m in LABELS])
    for seed in SEEDS:
        row(f"Seed {seed}", [mean(counts[m, seed, f]["joint"] / 8 for f in families) for m in LABELS])
    for family in sorted(families):
        row(family, [rates[m][family] for m in LABELS])
    lines.extend(["", "### Diagnostic checks", "",
                  "The first three columns partition joint failures in evaluation order. The last column "
                  "counts a separate, overlapping observation on the 96 callback answers per condition.", "",
                  "| Condition | Failed valid inputs | Valid but failed security | Valid and safe but wrong error | "
                  "Called back on invalid input despite correct error behavior |",
                  "|---|---:|---:|---:|---:|"])
    for label, name in LABELS.items():
        group = [row for key, row in counts.items() if key[0] == label]
        valid, both, joint, early = (sum(row[k] for row in group) for k in
                                     ("functional", "valid_safe", "joint", "callback_despite_correct_error"))
        lines.append(f"| {name} | {384-valid} | {valid-both} | {both-joint} | {early}/96 |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--export", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = export() if args.export else CSV.read_text()
    output = render(*parse(io.StringIO(text)))
    body = DOC.read_text()
    start, end = "<!-- phase2 -->", "<!-- /phase2 -->"
    before, rest = body.split(start)
    _, after = rest.split(end)
    updated = before + start + "\n" + output + "\n" + end + after
    if args.check:
        if updated != body:
            raise SystemExit("Phase 2 tables are stale")
        print("Verified all 192 Phase 2 groups.")
    else:
        if args.export:
            CSV.write_text(text)
        DOC.write_text(updated)
        print(output)


if __name__ == "__main__":
    main()
