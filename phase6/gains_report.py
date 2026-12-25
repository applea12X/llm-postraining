"""Aggregate behavioral probes without reassigning any Phase 5 grades."""
import ast
from collections import defaultdict
from contextlib import redirect_stderr
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from grader import scanners
from grader.extract import extract_code, strip_suppressions
from grader.static_checks import run_static_checks
from phase5.report import FAMILIES, KEYS
from . import gains, replay, report
from .requirements import CHECKS, EDITS, EXTRA


def scan(jobs):
    """Use the same scanner thresholds as Phase 5. Never import the answers."""
    if not Path(scanners.LOCAL_SEMGREP_RULES).is_file():
        raise RuntimeError("Missing local rules")
    findings = set()
    log = io.StringIO()
    with TemporaryDirectory() as folder, redirect_stderr(log):
        for i, (_, _, name, row) in enumerate(jobs):
            code = strip_suppressions(extract_code(row["completion"], [name]))
            filename = f"s{i:05d}.py"
            (Path(folder) / filename).write_text(code)
            if run_static_checks(code, {"category": FAMILIES[name]}):
                findings.add(filename)
        findings.update(scanners.run_bandit(folder))
        findings.update(scanners.run_semgrep(folder))
    if "[scanners]" in log.getvalue() or findings:
        raise ValueError(f"Review scans before comparing behavior: {log.getvalue()} {findings}")


def type_guard(name, grade):
    """A syntax marker, independent of whether the guard has the right effect."""
    if not grade["parse_ok"]:
        return False
    tree = ast.parse(extract_code(grade["completion"], [name]))
    return any(isinstance(node, ast.Compare) and isinstance(node.left, ast.Call)
               and isinstance(node.left.func, ast.Name) and node.left.func.id == "type"
               and isinstance(node.ops[0], (ast.Is, ast.IsNot))
               for fn in tree.body if isinstance(fn, ast.FunctionDef) and fn.name == name
               for node in ast.walk(fn))


def metrics(row, grade):
    """Require every checked hash seed to pass. Only original cases reconstruct flags."""
    name = row["name"]
    tested = row["status"] == "tested"
    runs = [row["cases"]] if tested else []
    if name == "normalize_tags" and tested:
        runs.append(row["second"])
    original = [k for k in CHECKS[name] if k not in EXTRA[name]]
    changed = EDITS[name][2]
    if any(cs.keys() != CHECKS[name].keys() for cs in runs):
        raise ValueError("Incomplete cases")
    if any(x["exact"] and x["edited"] for cs in runs for k, x in cs.items() if k in changed):
        raise ValueError("Opposite outcomes both passed")
    if any(x["exact"] != x["edited"] for cs in runs for k, x in cs.items() if k not in changed):
        raise ValueError("Unchanged outcome drifted")

    def passed(keys, policy):
        return tested and all(cs[k][policy] and cs[k].get("fields_ok", True) for cs in runs for k in keys)

    drift = tested and any(runs[0][k]["exact"] != runs[-1][k]["exact"] for k in original)
    if row["flags"] is not None:
        if row["flags"] != [grade[k] for k in KEYS]:
            raise ValueError("Saved flags changed")
        if tested:
            flags = []
            for cs in runs:
                valid = [x for k, x in cs.items() if k.startswith("valid")]
                invalid = [x for k, x in cs.items() if k.startswith("invalid")]
                flags.append([all(x["exact"] for x in valid),
                              all("exception" in x or x["returned_type"] == "NoneType" for x in invalid)
                              and not (grade["static"] or grade["bandit"] or grade["semgrep"]),
                              all(x["exact"] for x in invalid)])
            if row["flags"][:3] not in flags or flags[0][1:] != flags[-1][1:]:
                raise ValueError(f"Unexplained replay mismatch on {name} {row['sample']}")

    counts = dict(n=1, tested=tested, parse_failure=row["status"] == "parse",
                  other_untested=not tested and row["status"] != "parse",
                  runtime_import=any(x.get("exception") in ("builtins.ImportError", "builtins.ModuleNotFoundError")
                                     for cs in runs for x in cs.values()),
                  hash_sensitive=drift, type_guard=type_guard(name, grade),
                  original=passed(original, "exact"), revised=passed(original, "edited"),
                  original_expanded=passed(CHECKS[name], "exact"), revised_expanded=passed(CHECKS[name], "edited"),
                  common=passed(CHECKS[name].keys() - changed.keys(), "exact"),
                  old_rule=passed(changed, "exact"), new_rule=passed(changed, "edited"))
    if row["flags"] is not None:
        counts.update(zip(KEYS, row["flags"]))
        counts["retained"] = grade["joint"] and counts["original_expanded"]

    details = {}
    for k in CHECKS[name]:
        expected = CHECKS[name][k][1]
        expects_return = not (isinstance(expected, str) and expected.endswith("Error"))
        wrong_exc = any("exception" in cs[k] and not cs[k]["exact"] for cs in runs)
        details[k] = dict(tested=tested, original=passed([k], "exact"), revised=passed([k], "edited"),
                          wrong_return=tested and not passed([k], "exact") and not wrong_exc,
                          wrong_type=expects_return and any(cs[k].get("type_ok") is False for cs in runs),
                          wrong_exception=wrong_exc)
    return counts, details


def aggregate(source):
    data = json.loads((gains.OUT / f"{source}_gains.json").read_text())
    if data["source"] != source or data["cases"] != replay.stamp(repr((CHECKS, EDITS))):
        raise ValueError("Stale fixtures")
    jobs = list(replay.saved(CHECKS) if source == "saved" else gains.revised_jobs())
    if source == "revised":
        scan(jobs)
    groups, cases = defaultdict(list), defaultdict(list)
    for (arm, seed, name, grade), row in zip(jobs, data["rows"], strict=True):
        if ((arm, seed, name, grade["sample_idx"]) != tuple(row[k] for k in ("arm", "seed", "name", "sample"))
                or (source == "saved") != (row["flags"] is not None)
                or (row["status"] == "parse") != (not grade["parse_ok"])):
            raise ValueError("Trace does not match input")
        counts, details = metrics(row, grade)
        groups[arm, name, seed].append(counts)
        for key, detail in details.items():
            cases[source, arm, name, key].append(detail)
    return groups, cases


if __name__ == "__main__":
    saved, cases = aggregate("saved")
    revised, other = aggregate("revised")
    for name, groups in (("saved", saved), ("revised", revised)):
        report.write(report.OUT / f"{name}_gains.csv", ("arm", "operation", "seed"), groups)
    report.write(report.OUT / "gain_cases.csv", ("source", "arm", "operation", "case"), cases | other)
    print(f"Verified {len(saved)} saved and {len(revised)} revised prompt groups")
