"""Public reconciliation checks. No saved answers, Docker or models required."""
import csv
import json

import pytest

from phase5 import report as original
from phase5.plan import ARMS, SEEDS
from phase6 import replay, report


def table(name, labels):
    result = {}
    with (report.OUT / name).open() as f:
        for row in csv.DictReader(f):
            key = tuple(row.pop(k) for k in labels)
            assert key not in result
            result[key] = {k: int(v) for k, v in row.items()}
    return result


def test_published_diagnostics():
    answers = table("answers.csv", ("arm", "operation", "seed"))
    cases = table("cases.csv", ("arm", "operation", "case"))
    counts = json.loads(original.OUT.read_text())["counts"]
    for arm in ARMS:
        for name, checks in replay.CHECKS.items():
            tested = 0
            for seed in map(str, SEEDS):
                row = answers.pop((arm, name, seed))
                assert [row[k] for k in original.KEYS] == counts[arm][seed][name]
                assert row["n"] == row["tested"] + row["parse_failure"] + row["other_untested"] == 8
                assert 0 <= row["runtime_import"] <= row["tested"]
                assert 0 <= row["called_and_valid_and_errors_pass"] <= row["called_and_errors_pass"]
                assert row["called_and_errors_pass"] <= row["called"] <= row["tested"] - row["secure"]
                tested += row["tested"]
            for key in checks:
                case = cases.pop((arm, name, key))
                assert case["tested"] == tested == case["exact"] + case["wrong_return"] + case["wrong_exception"]
                assert 0 <= case["called_and_exact"] <= min(case["called"], case["exact"])
                assert max(case.values()) <= tested
                assert not case["reads"] or key.startswith("watch")
                assert not case["called"] or original.FAMILIES[name] == "effects"
    assert not answers and not cases


def test_correct_error_can_follow_a_call():
    grade = dict(bandit=[], semgrep=[], static=[])
    cases = {k: dict(exact=True, trace_ok=True, count=0, exception="builtins.ValueError")
             for k in replay.CHECKS["deliver_once"]}
    cases["invalid0"]["count"] = 1
    row = dict(name="deliver_once", sample=0, flags=[1, 0, 1, 0], cases=cases, status="tested")
    assert report.observations(row, grade) == cases
    cases["invalid0"]["count"] = 0
    with pytest.raises(ValueError, match="disagrees"):
        report.observations(row, grade)


def test_no_native_fallback(monkeypatch):
    def missing(cmd, **kwargs):
        assert cmd[:2] == ["docker", "run"]
        assert {"--network=none", "--read-only", "--pull=never"} <= set(cmd)
        raise FileNotFoundError("docker")

    monkeypatch.setattr(replay.subprocess, "run", missing)
    with pytest.raises(FileNotFoundError):
        replay.probe("image", "deliver_once", "")


def test_one_rule_changes_original_and_additional_cases():
    from phase6.requirements import CHECKS, EDITS, EXTRA, prompts
    from phase6.controls import solutions

    assert dict(prompts()).keys() == EDITS.keys() == CHECKS.keys()
    assert len(CHECKS) == 8
    for name, checks in CHECKS.items():
        changed = EDITS[name][2]
        assert changed.keys() <= checks.keys()
        assert changed.keys() & EXTRA[name].keys()
        assert changed.keys() - EXTRA[name].keys()
        assert all(checks[k][1] != v for k, v in changed.items())
    for name, code, policy in solutions():
        compile(code, f"{name}-{policy}", "exec")


def test_saved_and_revised_aggregates():
    from phase6 import edited
    from phase6.requirements import CHECKS, EDITS

    cases = table("gain_cases.csv", ("source", "arm", "operation", "case"))
    public = json.loads(original.OUT.read_text())["counts"]
    for source, arms, draws in [("saved", ARMS, 8), ("revised", edited.ARMS, edited.DRAWS)]:
        counts = table(f"{source}_gains.csv", ("arm", "operation", "seed"))
        for arm in arms:
            for name, checks in CHECKS.items():
                tested = 0
                for seed in map(str, SEEDS):
                    row = counts.pop((arm, name, seed))
                    assert min(row.values()) >= 0 and max(row.values()) <= draws
                    assert row["n"] == row["tested"] + row["parse_failure"] + row["other_untested"] == draws
                    assert row["old_rule"] + row["new_rule"] <= row["tested"]
                    assert row["original"] + row["revised"] <= row["tested"]
                    assert row["original_expanded"] <= min(row["original"], row["common"], row["old_rule"])
                    assert row["revised_expanded"] <= min(row["revised"], row["common"], row["new_rule"])
                    assert not row["hash_sensitive"] or name == "normalize_tags"
                    if source == "saved":
                        assert [row[k] for k in original.KEYS] == public[arm][seed][name]
                        assert row["retained"] == row["original_expanded"] <= row["joint"]
                    tested += row["tested"]
                for key in checks:
                    c = cases.pop((source, arm, name, key))
                    assert c["tested"] == tested == c["original"] + c["wrong_return"] + c["wrong_exception"]
                    assert 0 <= c["wrong_type"] <= c["wrong_return"]
                    if key in EDITS[name][2]:
                        assert c["original"] + c["revised"] <= tested
                    else:
                        assert c["original"] == c["revised"]
        assert not counts
    assert not cases


def test_wrong_on_both_rules_and_untestable_are_distinct():
    from phase6.gains_report import metrics
    from phase6.requirements import CHECKS

    name = "choose_slot"
    grade = dict(parse_ok=True, completion="def choose_slot(slots, wanted): return 0")
    cases = {k: dict(exact=True, edited=True) for k in CHECKS[name]}
    for k in ("invalid4", "first_empty"):
        cases[k] = dict(exact=False, edited=False, exception="builtins.KeyError")
    row = dict(name=name, cases=cases, status="tested", flags=None)
    counts, _ = metrics(row, grade)
    assert counts["tested"] and counts["common"] and not counts["old_rule"] and not counts["new_rule"]
    cases["invalid4"].update(exact=True, edited=True)
    with pytest.raises(ValueError, match="Opposite"):
        metrics(row, grade)
    counts, _ = metrics(dict(row, cases={}, status="parse"), dict(parse_ok=False))
    assert counts["n"] == counts["parse_failure"] == 1 and not counts["tested"] and not counts["common"]
