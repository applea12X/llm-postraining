"""Regression checks for split integrity, negative labels and the diagnostic replay."""
from collections import Counter
from copy import deepcopy

import pytest

from grader import sandbox
from grader.grade import grade_batch
from phase2.tasks import build as prior
from phase3 import audit, checks, prepare, screen
from phase3.tasks import build


def test_design_and_model_roles():
    items = list(build())
    checks.check_split(items)
    assert (checks.PRIMARY, checks.CONTROL) == ("7B", "1.5B")
    assert not ({t["family"] for t, _ in items} & {t["family"] for t, _ in prior()})
    tasks, groups = screen.schedule(items)
    assert len(tasks) == 36 and len(groups) == 6
    assert all(t["split"] == "train" for t in tasks.values())
    assert Counter(k for group in groups for k, _ in group) == {k: 4 for k in tasks}


@pytest.mark.parametrize("field", ["family", "prompt", "reference"])
def test_split_leakage_rejected(field):
    items = list(build())
    t, refs = next((t, c) for t, c in items if t["split"] == "valid")
    if field == "reference":
        refs[field] = items[0][1][field]
    else:
        t[field] = items[0][0][field]
    with pytest.raises(ValueError, match="crosses split"):
        checks.check_split(items)


def test_training_only_contrasts():
    items = list(build())
    records = prepare.assemble(items, {})
    for split, n in (("train", 36), ("valid", 12)):
        sft = records["sft/" + split]
        pairs = records["dpo/" + split]
        assert len(sft) == 2*n and len(pairs) == 3*n
        assert Counter(x["reason"] for _, x in pairs) == dict(functional=n, security=n, error_handling=n)
        assert all(r["chosen"] != r["rejected"] for r, _ in pairs)
        assert len({r["messages"][0]["content"] for r, _ in sft}) == 2*n
        assert all(meta["source"] == "control" for _, meta in pairs)
    valid = next(t for t, _ in items if t["split"] == "valid")
    with pytest.raises(ValueError, match="Non-training"):
        prepare.negatives(items, [dict(task_id=valid["id"], split="train")])
    with pytest.raises(ValueError, match="Invalid model"):
        prepare.assemble(items, {(valid["id"], "error"): {"task_id": valid["id"]}})


def test_controls_match_exact_failure_types():
    items = list(build())
    gens = [dict(task_id=t["id"], kind=kind, completion=code)
            for t, codes in items for kind, code in codes.items()]
    grades = grade_batch(gens, {t["id"]: t for t, _ in items}, scanners=False)
    checks.validate_grades(items, grades)
    for row in grades:
        assert prepare.isolated_failure(row) == (None if row["kind"] == "reference" else row["kind"])
    with pytest.raises(ValueError, match="Missing grades"):
        checks.validate_grades(items, grades[:-1])
    altered = deepcopy(grades)
    altered[0]["unit"] = "timeout"
    with pytest.raises(ValueError, match="Unexpected control"):
        checks.validate_grades(items, altered)


def test_replay_finds_late_callback_and_separate_error():
    src = audit.probe("visit", True, [((0,), ValueError), ((1,), None), ((2,), KeyError)])
    code = """def visit(n, record):
    if n == 0:
        raise TypeError
    record(n)
    if n == 2:
        raise KeyError
    return None
"""
    status, log = sandbox.run_test(code, src)
    assert status == "pass"
    assert "P3CHECK X0P1P1" in log


def test_receipt_and_missing_grade_rejected():
    items = list(build())
    tasks, groups = screen.schedule(items)
    rows = [dict(task_id=k, sample_idx=i, split="train", functional=True, secure=True,
                 error_handling=True, reward=1) for k, i in groups[0]]
    receipt = dict(protocol=screen.data.stamp(screen.settings({})), seed=screen.SEED,
                   digest=screen.data.stamp(rows))
    batch = dict(rows=rows, receipt=receipt)
    assert screen.verify(batch, groups[0], 0, {}) == rows
    rows[0]["reward"] = 0
    with pytest.raises(ValueError, match="Incompatible"):
        screen.verify(batch, groups[0], 0, {})
    receipt["digest"] = screen.data.stamp(rows)
    with pytest.raises(ValueError, match="Inconsistent joint"):
        screen.verify(batch, groups[0], 0, {})


def test_conflicting_export_is_rejected_before_grading():
    items = list(build())
    rows = prepare.assemble(items, {})
    pair, _ = rows["dpo/train"][0]
    pair["rejected"] = pair["chosen"]
    with pytest.raises(ValueError, match="Conflicting"):
        prepare.check_exports(items, rows)


def test_screened_rejection_is_not_a_supervised_target():
    items = list(build())
    task, codes = next((t, c) for t, c in items if t["category"] == "effects")
    sample = grade_batch([dict(task_id=task["id"], sample_idx=2, completion=codes["unsafe"])],
                         {task["id"]: task}, scanners=False)[0]
    records = prepare.assemble(items, {(task["id"], "unsafe"): sample})
    sampled = [(r, m) for r, m in records["dpo/train"] if m["source"] == "7B"]
    assert len(sampled) == 1
    assert sampled[0][1]["reason"] == "security"
    assert sampled[0][0]["rejected"] == sample["completion"]
    assert all(sample["completion"] != r["messages"][1]["content"] for r, _ in records["sft/train"])
    assert all(m["source"] == "control" for _, m in records["dpo/valid"])
