"""Offline regression tests for the three checks and the family partition."""
from collections import Counter

import pytest

from grader import grade
from prompts.contracts import build
from signal_data import (assemble, check_controls, legacy_families, make_rows,
                         prompt_key, recover)


def test_reference_and_control_matrix():
    new = list(build())
    tasks = {t["id"]: t for t, _ in new}
    assert len(tasks) == 54
    assert Counter(t["split"] for t in tasks.values()) == {"train": 36, "valid": 6, "test": 12}
    gens = [dict(task_id=t["id"], completion=code, kind=k)
            for t, c in new for k, code in c.items()]
    grades = grade.grade_batch(gens, tasks, scanners=False)
    check_controls(new, grades)
    assert all(g["functional"] for g in grades)
    assert all(g["error_handling"] is False and g["secure"] for g in grades if g["kind"] == "wrong_error")
    assert any(g["error_handling"] and not g["secure"] for g in grades)
    assert sum(g["reward"] for g in grades) == len(tasks)


def test_abort_or_blanket_rejection_cannot_earn_reward():
    t, _ = next(build())
    prefix = f"def {t['funcs'][0]}(*args): "
    for body in ["raise ValueError()", "raise SystemExit(0)", "return None"]:
        g, = grade.grade_batch([dict(task_id=t["id"], completion=prefix+body)], {t["id"]: t}, scanners=False)
        assert not g["functional"] and not g["reward"]


@pytest.mark.parametrize("status", ["error", "timeout", "import_error", None])
@pytest.mark.parametrize("required", ["unit", "exploit", "error_test"])
def test_incomplete_checks_fail_closed(monkeypatch, status, required):
    t, c = next(build())
    monkeypatch.setattr(grade, "run_test", lambda code, test, timeout: (
        status if test == t[required] else "pass", "log"))
    g, = grade.grade_batch([dict(task_id=t["id"], completion=c["reference"])],
                           {t["id"]: t}, scanners=False)
    assert not g["reward"]


def test_legacy_does_not_report_unmeasured_errors_as_success():
    t, c = next(build())
    t.pop("error_test")
    g, = grade.grade_batch([dict(task_id=t["id"], completion=c["reference"])],
                           {t["id"]: t}, scanners=False)
    assert g["error_handling"] is None and g["reward"] == 1


def test_new_sft_and_pairs_are_grouped_and_exclude_test():
    new = list(build())
    validation = {t["family"] for t, _ in new if t["split"] == "valid"}
    test_ids = {t["id"] for t, _ in new if t["split"] == "test"}
    records = list(make_rows({}, [], {}, new))
    buckets = assemble(records + records, validation)
    for kind in ("sft", "dpo"):
        for part, n in [("train", 72), ("valid", 12)]:
            rows = buckets[kind, part]
            assert len(rows) == n
            assert all((meta["family"] in validation) == (part == "valid") for _, meta in rows)
            assert not any(meta["task_id"] in test_ids for _, meta in rows)


def test_shared_functions_and_variants_link_transitively():
    tasks = {k: dict(split="train", funcs=funcs) for k, funcs in
             [("a", ["f"]), ("b", ["f", "g"]), ("c", ["g"]), ("d", ["h"])]}
    tasks["e"] = dict(split="train", funcs=["other"], base="b")
    fam = legacy_families(tasks)
    assert fam["e"] == fam["a"] == fam["c"] != fam["d"]


def test_no_prompt_or_solution_leakage_across_formats():
    def sft(prompt, code):
        return ("sft", "train", "a", dict(messages=[dict(content=prompt), dict(content=code)]), None)
    stub = "```python\nimport os\n\ndef f():\n    pass"
    def pair(prompt, code):
        return ("dpo", "valid", "b", dict(prompt=prompt, chosen=code, rejected="x=0"), "security")
    assert prompt_key(stub) == prompt_key(stub.replace("import os", "import sys"))
    for bad in [pair("other", "x = 1 # equivalent"), pair(prompt_key(stub), "x=2")]:
        with pytest.raises(ValueError, match="contamination"):
            assemble([sft(stub, "x=1"), bad], {"valid"})


def test_recovery_rejects_unrecognized_tasks(tmp_path):
    grade.write_jsonl(tmp_path/"sft/train.jsonl", [dict(messages=[dict(content="unknown")])])
    with pytest.raises(ValueError, match="ambiguous"):
        list(recover({}, tmp_path))


def test_failure_diagnostics_do_not_change_reward():
    from contract_eval import split_errors
    t, c = next(build())
    tasks = {t["id"]: t}
    rows = grade.grade_batch([dict(task_id=t["id"], completion=code)
                              for code in c.values()], tasks, scanners=False)
    rewards = [r["reward"] for r in rows]
    split_errors(rows, tasks)
    assert [r["reward"] for r in rows] == rewards
    assert [(r["type_handling"], r["domain_handling"]) for r in rows] == [
        (True, True), (False, True), (True, False)]


def test_no_mixing_sample_sets():
    from contract_eval import check_rows, pilot, N
    rs = [dict(task_id="sample", sample_idx=i, adapter=None, temp=.8,
               model=pilot.MODEL, system="none") for i in range(N)]
    check_rows(rs, ["sample"], "base")
    with pytest.raises(ValueError):
        check_rows(rs, ["sample"], "r5")
    with pytest.raises(ValueError):
        check_rows(rs[:-1] + rs[:1], ["sample"], "base")


def test_reuse_requires_same_protocol(tmp_path, monkeypatch):
    from contract_eval import seed_cache
    import json
    monkeypatch.chdir(tmp_path)
    (tmp_path / "configs").mkdir()
    config = {"primary": "r5", "adapters": {"r5": "old"}, "seed": 0}
    (tmp_path / "configs/codesec.exploratory.protocol.json").write_text(json.dumps(config))
    with pytest.raises(ValueError, match="protocol changes"):
        seed_cache(dict(config, seed=1), {})


def test_summary_paired_rosters_and_missing_rows(tmp_path, monkeypatch):
    import json
    import contract_eval as ev

    monkeypatch.chdir(tmp_path)
    out = tmp_path/"results/contracts"
    monkeypatch.setattr(ev, "WORK", out)
    monkeypatch.setattr(ev, "TASKS", out/"tasks.jsonl")
    monkeypatch.setattr(ev.suite, "EXPLORATORY_LOCK", tmp_path/"lock.json")
    tasks = [dict(id=f"t{i}__{mode}", split="test", family=f"f{i}", category=cat)
             for i, cat in enumerate(("bounds", "sqli", "validation", "archive"))
             for mode in ("strict", "optional")]
    grade.write_jsonl(ev.TASKS, tasks)
    monkeypatch.setattr(ev, "load_tasks", lambda **kw: {t["id"]:t for t in tasks})
    lock = dict(assignments={"a":"dev", "b":"dev", "c":"final"}, groups={"a":"x", "b":"y", "c":"z"})
    ev.suite.EXPLORATORY_LOCK.write_text(json.dumps(lock))
    external = {}
    for m, path in ev.MODELS.items():
        rows = [dict(task_id=t["id"], sample_idx=i, system="none", model=ev.pilot.MODEL,
                     adapter=str(path) if path else None, temp=.8, category=t["category"],
                     functional=True, secure=True, error_handling=True, type_handling=True,
                     domain_handling=True, reward=1 if m=="contracts" else 0)
                for t in tasks for i in range(ev.N)]
        grade.write_jsonl(out/f"{m}.graded.jsonl", rows)
        grade.write_jsonl(out/f"legacy_{m}.graded.jsonl", rows)
        human = dict(results=[dict(task_id=f"HumanEval/{i}", passed=True) for i in range(40)])
        ((out if m=="contracts" else out.parent)/f"humaneval_{m}.json").write_text(json.dumps(human))
        external[m] = [dict(id=k, raw=["pass","pass"], cleaned=["pass","pass"])
                       for k in ("a", "b") for _ in range(ev.N)]
    (out/"exploratory.json").write_text(json.dumps(dict(models=external, protocol="test")))
    ev.report()
    assert "+100.0 percentage points" in (out/"report.md").read_text()
    grade.write_jsonl(out/"contracts.graded.jsonl", rows[:-1])
    with pytest.raises(ValueError, match="Incomplete"):
        ev.report()
