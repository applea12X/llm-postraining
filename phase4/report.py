"""Verify paired operation results from counts, or export the private Phase 4 grades."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import io
from pathlib import Path
from statistics import mean

from codesec.report import compare
from .tasks import build, cases

LABELS = {"base": "Unchanged 7B", "sft": "7B SFT", "frozen": "Frozen 1.5B SFT"}
SEEDS = (25000, 25001, 25002)
METRICS = ("functional", "secure", "error_handling", "joint")
HEADER = ("condition", "seed", "family", "n", *METRICS, "tested", "called", "called_with_right_error")
CSV = Path("phase4/family_counts.csv")
DOC = Path("PHASE4.md")


def callback_probes():
    probes = {}
    for category, signature, _, _, _, invalid, *_ in cases():
        if category != "effects":
            continue
        name = signature.partition("(")[0]
        lines = ["calls = []", "def record(x):", "    calls.append(x)", "    return len(calls)",
                 "observed = False"]
        for args, _ in invalid:
            lines.extend(["calls.clear()", f"attempt(lambda: m.{name}(*{args!r}, record))",
                          "observed = observed or bool(calls)"])
        lines.append("print('P4TRACE', int(observed))")
        probes[name] = "\n".join(lines)
    return probes


def callback_check(row, task, probe):
    from grader import sandbox
    from grader.extract import extract_code, strip_demo_code, strip_suppressions
    if not sandbox.USE_SANDBOX:
        raise RuntimeError("The diagnostic requires the project sandbox")
    if row["exploit"] in (None, "import_error", "timeout") or row["missing_funcs"]:
        return None
    code = strip_suppressions(extract_code(row["completion"], task["funcs"]))
    status, text = sandbox.run_test(strip_demo_code(code, task["funcs"])[0], probe)
    _, sep, flag = text.strip().rpartition("P4TRACE ")
    if status != "pass" or not sep or flag not in ("0", "1"):
        raise ValueError("Incomplete diagnostic")
    if flag == "1" and row["secure"]:
        raise ValueError("Unexpected side effect on a previously safe answer")
    return int(flag)


def export():
    from .run import ROOT, freeze, read_run, verify_trained

    tasks, protocol = freeze()
    key = verify_trained(protocol)
    probes = callback_probes()
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(HEADER)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for arm in LABELS:
            for seed in SEEDS:
                rows, _ = read_run(ROOT / f"{arm}_{seed}.json", tasks, key, arm, seed)
                for tid, task in sorted(tasks.items()):
                    family = task["family"]
                    group = [r for r in rows if r["task_id"] == tid]
                    tested = called = correct = 0
                    if family in probes:
                        jobs = [pool.submit(callback_check, r, task, probes[family]) for r in group]
                        for row, job in zip(group, jobs, strict=True):
                            flag = job.result()
                            tested += int(flag is not None)
                            called += int(bool(flag))
                            correct += int(bool(flag) and row["error_handling"])
                    writer.writerow([arm, seed, family, len(group),
                                     *(sum(int(r[k]) for r in group) for k in METRICS), tested, called, correct])
    return stream.getvalue()


def parse(stream):
    reader = csv.reader(stream)
    if tuple(next(reader)) != HEADER:
        raise ValueError("Unexpected columns")
    families = {t["family"]: t["category"] for t, _ in build()}
    wanted = {(arm, s, f) for arm in LABELS for s in SEEDS for f in families}
    counts = {}
    for arm, seed, family, *cells in reader:
        key = arm, int(seed), family
        n, a, b, c, joint, tested, called, correct = map(int, cells)
        if (key not in wanted or n != 8 or not max(0, a+b+c-2*n) <= joint <= min(a,b,c) <= max(a,b,c) <= n
                or not max(0, called+c-n) <= correct <= min(c, called) or not called <= tested <= n
                or called > n-b or tested and families[family] != "effects"):
            raise ValueError(f"Bad or duplicate counts for {key}")
        wanted.remove(key)
        counts[key] = dict(zip(HEADER[4:], map(int, cells[1:])))
    if wanted or len(families) != 16:
        raise ValueError("Incomplete comparison")
    return counts, families


def render(counts, families):
    def rates(arm, metric="joint"):
        return {f: sum(counts[arm, s, f][metric] for s in SEEDS)/24 for f in families}

    joint = {arm: rates(arm) for arm in LABELS}
    lines = ["| Model | Functional | Security | Error handling | Joint | Joint passes |",
             "|---|---:|---:|---:|---:|---:|"]
    for arm, name in LABELS.items():
        totals = [sum(r[k] for (m, _, _), r in counts.items() if m == arm) for k in METRICS]
        lines.append(f"| {name} | " + " | ".join(f"{v/384:.2%}" for v in totals) + f" | {totals[-1]}/384 |")
    lines += ["", "### Paired differences in percentage points", "",
              "| 7B SFT compared with | Metric | Change | 95% interval | Operations won / tied / lost |",
              "|---|---|---:|---:|---:|"]
    for baseline in ("base", "frozen"):
        for k in ("joint", "functional", "secure", "error_handling"):
            a, b = rates(baseline, k), rates("sft", k)
            _, _, diff, ci, _ = compare(a, b, {f: f for f in families})
            won = sum(b[f] > a[f] for f in families)
            lost = sum(b[f] < a[f] for f in families)
            metric = {"secure": "Security", "error_handling": "Error handling"}.get(k, k.capitalize())
            lines.append(f"| {LABELS[baseline]} | {metric} | {100*diff:+.2f} | {100*ci[0]:+.2f} to "
                         f"{100*ci[1]:+.2f} | {won} / {len(a)-won-lost} / {lost} |")
    lines += ["", "### Joint success by group and sampling seed", "",
              "| Group | " + " | ".join(LABELS.values()) + " |", "|---|---:|---:|---:|"]

    def row(name, values):
        lines.append(f"| {name} | " + " | ".join(f"{v:.2%}" for v in values) + " |")

    for category in sorted(set(families.values())):
        row(category, [mean(joint[m][f] for f in families if families[f] == category) for m in LABELS])
    for s in SEEDS:
        row(f"Seed {s}", [mean(counts[m, s, f]["joint"]/8 for f in families) for m in LABELS])
    lines += ["", "### Callback diagnostic", "",
              "| Model | Replayed | Invalid input triggered callback | Also passed error checks |",
              "|---|---:|---:|---:|"]
    for m, name in LABELS.items():
        tested, called, correct = (sum(r[k] for (arm, _, _), r in counts.items() if arm == m)
                                   for k in HEADER[-3:])
        lines.append(f"| {name} | {tested}/96 | {called} | {correct} |")
    lines += ["", "### Joint passes per operation out of 24", "",
              "| Operation | " + " | ".join(LABELS.values()) + " |", "|---|---:|---:|---:|"]
    for f in sorted(families):
        lines.append(f"| {f} | " + " | ".join(str(round(24*joint[m][f])) for m in LABELS) + " |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    text = export() if args.export else CSV.read_text()
    output = render(*parse(io.StringIO(text)))
    body = DOC.read_text()
    start, end = "<!-- phase4 -->", "<!-- /phase4 -->"
    before, rest = body.split(start)
    _, after = rest.split(end)
    updated = before + start + "\n" + output + "\n" + end + after
    if args.export:
        CSV.write_text(text)
        DOC.write_text(updated)
        print(output)
    elif updated != body:
        raise SystemExit("Stale Phase 4 report")
    else:
        print("Verified all 144 Phase 4 groups.")


if __name__ == "__main__":
    main()
