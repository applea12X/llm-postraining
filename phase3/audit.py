"""Replay individual invalid calls on verified Phase 2 7B outputs. No new inference."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from grader import sandbox
from grader.extract import extract_code, strip_demo_code, strip_suppressions
from phase2 import tasks, report

ARMS = ("plain", "generic", "targeted")
OUT = Path("results/phase3")
CODES = set("PXNVR")


def probe(name, effects, invalid):
    # Capture all invalid calls, even when the first one would terminate an assertion suite.
    lines = ["nan, inf = float('nan'), float('inf')", "flags = []", "calls = []",
             "def record(x):\n    calls.append(x)\n    return 'ack'"]
    for args, exc in invalid:
        check = f"type(value) is {exc.__name__}" if exc else "False"
        lines += ["calls.clear()", f"kind, value = res(lambda: m.{name}(*{args!r}{', record' if effects else ''}))",
                  "if kind == 'exc':",
                  f"    flag = 'P' if {check} else " + ("'X'" if exc else "'R'"),
                  "elif value is None:", "    flag = " + ("'N'" if exc else "'P'"),
                  "else:", "    flag = 'V'", "flags.append(flag + str(int(bool(calls))))"]
    return "\n".join(lines + ["print('P3CHECK', ''.join(flags))"])


def replay(job):
    row, task, src, n = job
    if row["error_test"] in (None, "import_error", "timeout"):
        return None
    code = strip_suppressions(extract_code(row["completion"], task["funcs"]))
    status, text = sandbox.run_test(strip_demo_code(code, task["funcs"])[0], src)
    _, sep, flags = text.strip().rpartition("P3CHECK ")
    if (status != "pass" or not sep or len(flags) != n*2 or set(flags[::2]) - CODES
            or set(flags[1::2]) - {"0", "1"}):
        raise ValueError(f"Unusable diagnostic on {task['id']}: {status}")
    if (flags[::2] == "P" * n) != row["error_handling"]:
        raise ValueError(f"Replay and archived error grades disagree for {task['id']}")
    return flags


def summarize(rows, roster, tests):
    stats = defaultdict(Counter)
    jobs = [(r, roster[r["task_id"]], *tests[r["task_id"]]) for r in rows]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for row, flags in zip(rows, pool.map(replay, jobs), strict=True):
            task = roster[row["task_id"]]
            for key in ("all", task["category"], task["family"]):
                totals = stats[key]
                totals["n"] += 1
                totals["joint"] += int(row["joint"])
                totals["valid_failure"] += int(not row["functional"])
                if flags is None:
                    totals["unavailable"] += 1
                    totals["skip_" + str(row["error_test"])] += 1
                    continue
                totals["replayed"] += 1
                for code, label in zip("XNVR", ("wrong_exception", "none_instead", "returned_value", "raised_instead")):
                    totals[label] += int(code in flags[::2])
                called = "1" in flags[1::2]
                totals["premature"] += int(called)
                totals["premature_correct_error"] += int(called and row["error_handling"])
                totals["premature_otherwise_correct"] += int(called and row["error_handling"] and row["functional"])
                for i, flag in enumerate(flags[::2]):
                    if key == task["family"] and flag != "P":
                        totals[f"case_{i}"] += 1
    return dict(stats)


def audit():
    from phase2.run import OUT as archive, read_run
    from experiment_v2.data import stamp
    if not sandbox.USE_SANDBOX:
        raise RuntimeError("Requires the project sandbox")
    lock = json.loads((archive / "protocol.json").read_text())
    protocol = stamp(lock)
    items = list(tasks.build())
    roster = {t["id"]: t for t, _ in items}
    if (lock["tasks"] != stamp(items) or protocol not in report.DOC.read_text()
            or lock["arms"]["plain"] != ["7B", None]):
        raise ValueError("Expected the published Phase 2 protocol")
    tests = {}
    for category, signature, _, _, _, invalid, *_ in tasks.cases():
        name = signature.split("(")[0]
        tests["p2_" + name] = probe(name, category == "effects", invalid), len(invalid)
    with report.CSV.open() as f:
        counts, families = report.parse(f)
    output = {"protocol": protocol}
    for arm in ARMS:
        rows = [r for seed in report.SEEDS for r in
                read_run(archive / f"{arm}_{seed}.json", roster, protocol, arm, seed)[0]]
        output[arm] = summarize(rows, roster, tests)
        for family in families:
            archived = [counts[arm, s, family] for s in report.SEEDS]
            found = output[arm][family]
            if (found["n"] != 24 or found["joint"] != sum(x["joint"] for x in archived)
                    or found["valid_failure"] != 24 - sum(x["functional"] for x in archived)
                    or found["premature_correct_error"] != sum(x["callback_despite_correct_error"] for x in archived)):
                raise ValueError(f"Published counts differ for {arm} {family}")
        print(arm, output[arm]["all"], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "audit.json").write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    audit()
