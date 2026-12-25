"""Check saved grades against private traces and export only aggregate counts."""
from collections import defaultdict
import csv
import json
from pathlib import Path

from phase5.report import KEYS
from .replay import CHECKS, TRACE, saved

OUT = Path("phase6")


def observations(row, grade):
    """Check the frozen fixtures only. Extra probes never participate in grading."""
    cases = row["cases"]
    if row["status"] != "tested":
        return {}
    if cases.keys() != CHECKS[row["name"]].keys():
        raise ValueError("Missing cases")
    valid = [x for k, x in cases.items() if k.startswith("valid")]
    invalid = [x for k, x in cases.items() if k.startswith("invalid")]
    functional = all(x["exact"] and x["trace_ok"] for x in valid)
    secure = (all(not x["count"] and ("exception" in x or x["returned_type"] == "NoneType")
                  for x in invalid)
              and ("mixed" not in cases or cases["mixed"]["exact"])
              and not (grade["bandit"] or grade["semgrep"] or grade["static"]))
    errors = all(x["exact"] for x in invalid)
    if [functional, secure, errors] != row["flags"][:3]:
        raise ValueError(f"Replay disagrees with saved flags for {row['name']} / {row['sample']}")
    return cases


def summarize(rows):
    groups, fixtures = defaultdict(list), defaultdict(list)
    for (arm, seed, name, grade), row in zip(saved(), rows, strict=True):
        if ((arm, seed, name, grade["sample_idx"]) != tuple(row[k] for k in ("arm", "seed", "name", "sample"))
                or row["flags"] != [grade[k] for k in KEYS]
                or (row["status"] == "parse") != (not grade["parse_ok"])):
            raise ValueError("Trace and original answer do not match")
        cases = observations(row, grade)
        called = any(x["count"] for k, x in cases.items() if k.startswith("invalid"))
        imports = any(x.get("exception") in ("builtins.ImportError", "builtins.ModuleNotFoundError")
                      for x in cases.values())
        groups[arm, name, seed].append(dict(
            n=1, tested=bool(cases), parse_failure=row["status"] == "parse",
            other_untested=not cases and row["status"] != "parse", runtime_import=imports,
            **dict(zip(KEYS, row["flags"])), called=called,
            called_and_errors_pass=called and grade["error_handling"],
            called_and_valid_and_errors_pass=called and grade["functional"] and grade["error_handling"],
            read_on_denial=any(x["reads"] for x in cases.values())))
        for key in CHECKS[name]:
            if not cases:
                continue
            x = cases[key]
            fixtures[arm, name, key].append(dict(
                tested=1, exact=x["exact"], wrong_return=not x["exact"] and "value" in x,
                wrong_exception=not x["exact"] and "exception" in x,
                trace_mismatch=not x["trace_ok"], called=x["count"] > 0,
                called_and_exact=x["count"] > 0 and x["exact"], reads=bool(x["reads"]),
                joint_and_inexact=grade["joint"] and not x["exact"]))
    return groups, fixtures


def write(path, labels, groups):
    fields = list(next(iter(groups.values()))[0])
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow([*labels, *fields])
        for key, rows in sorted(groups.items()):
            writer.writerow([*key, *(sum(int(r[k]) for r in rows) for k in fields)])


if __name__ == "__main__":
    groups, fixtures = summarize(json.loads(TRACE.read_text())["rows"])
    write(OUT / "answers.csv", ("arm", "operation", "seed"), groups)
    write(OUT / "cases.csv", ("arm", "operation", "case"), fixtures)
    print(f"Verified {len(groups)} operation/seed groups and exported {len(fixtures)} case groups")
