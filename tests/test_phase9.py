"""Offline tests for Phase 9. No model, saved answers or Docker required."""
import json

import pytest

from phase9 import design, evaluate, report, tasks, train_tasks


def scores(change=.2, low=.1):
    x = (.5, .5+change, change, low, change+.1)
    keys = [(s, k) for s in ("held", "stub", "cweval", "contracts") for k in evaluate.KEYS]
    return {k: x for k in keys+[("human", "joint"), ("general_stripped", "joint")]}


def test_frozen_files_are_unchanged():
    for f, want in evaluate.json.loads(evaluate.FROZEN.read_text()).items():
        assert evaluate.hashlib.sha256(evaluate.Path(f).read_bytes()).hexdigest() == want


def test_every_limit_is_checked():
    assert len(evaluate.gates(scores())) == len(design.GATES)
    assert all(r[3] for r in evaluate.gates(scores()))


def test_limits_fail_on_losses():
    assert not any(r[3] for r in evaluate.gates(scores(-.2, -.3)))
    c = scores()
    c["held", "joint"] = (.5, .7, .2, -.01, .4)
    assert [r[0] for r in evaluate.gates(c) if not r[3]] == ["New tasks, both"]


def test_held_out_and_training_tasks_do_not_overlap():
    held, train = tasks.build(), train_tasks.build()
    assert len(held) == 34 and len(train) == 62 and not held.keys() & train.keys()
    assert not {f for t in held.values() for f in t["funcs"]} & {f for t in train.values() for f in t["funcs"]}


def test_training_stops_on_the_a5_failure_but_not_on_a_healthy_start():
    pytest.importorskip("mlx.optimizers")
    from phase9 import train
    train.check(20, 1.3)
    train.check(100, .2)
    for step, loss in ((140, 2.293), (20, float("nan"))):
        with pytest.raises(train.Diverged):
            train.check(step, loss)


def test_published_tables_match_counts():
    d = json.loads(report.COUNTS.read_text())
    report.validate(d)
    assert report.tables(d) in report.DOC.read_text()


def test_explicit_mask_replaces_the_causal_shortcut():
    mx = pytest.importorskip("mlx.core")
    from phase9 import train
    call = train.masked(lambda q, k, v, cache, scale, mask: mask)
    q = mx.zeros((1, 1, 3, 2))
    assert call(q, q, q, None, 1.0, "causal").tolist() == [[True, False, False], [True, True, False], [True]*3]
    with pytest.raises(ValueError):
        call(q, q, q, object(), 1.0, "causal")


def test_strip_removes_only_example_code():
    from phase8 import strip_check
    src = "```python\nimport os\nLIMIT = 3\ndef f(x):\n    print(x)\n    return x\nn = int(input())\nprint(f(n))\n```"
    out = strip_check.strip(src)
    assert "input()" not in out and "print(f(n))" not in out
    assert "import os" in out and "LIMIT = 3" in out and "print(x)" in out
    for clean in ("```python\ndef f():\n    return 1\n```", "```python\ndef f(:\n```"):
        assert strip_check.strip(clean) == clean
