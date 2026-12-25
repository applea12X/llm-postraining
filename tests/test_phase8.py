"""Offline tests for Phase 8. No model, saved answers or Docker required."""
import copy
import json

import pytest

from phase8 import design, report, strip_check


def data():
    return json.loads(report.COUNTS.read_text())


def test_published_tables_match_counts():
    d = data()
    report.validate(d)
    assert report.tables(d) in report.DOC.read_text()


def test_validation_rejects_impossible_counts():
    d = copy.deepcopy(data())
    next(iter(d["final"]["fresh"]["base"].values()))[:] = [2, 2, 3]
    with pytest.raises(ValueError):
        report.validate(d)


def test_limits_are_the_ones_set_before_training():
    assert design.GATES == dict(fresh_joint_gain=.15, cweval_joint_gain=.05, contracts_joint_gain=0.0,
                                humaneval_max_net_loss=3, general_max_drop=.02, fresh_functional_max_drop=.03)


def test_strip_removes_only_example_code():
    src = "```python\nimport os\nLIMIT = 3\ndef f(x):\n    print(x)\n    return x\nn = int(input())\nprint(f(n))\n```"
    out = strip_check.strip(src)
    assert "input()" not in out and "print(f(n))" not in out
    assert "import os" in out and "LIMIT = 3" in out and "print(x)" in out


def test_strip_leaves_clean_and_broken_answers_alone():
    for src in ("```python\ndef f():\n    return 1\n```", "```python\ndef f(:\n```"):
        assert strip_check.strip(src) == src


def test_fresh_and_training_tasks_do_not_share_names():
    from phase8 import tasks, train_tasks
    fresh = {t["id"] for t in tasks.TASKS}
    extra = {t["id"] for t in train_tasks.TASKS}
    assert len(fresh) == 39 and len(extra) == 60 and not fresh & extra
