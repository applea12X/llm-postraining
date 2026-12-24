"""Offline checks for the matched-token study."""
from collections import Counter
import json
import random

import pytest

from phase5 import plan, report, tasks
from phase4.tasks import build as earlier


def test_exact_subset_no_truncation():
    assert sorted(plan.remainder([0,1,2], [3,4,6], 9, random.Random(0))) == [0,2]
    with pytest.raises(ValueError):
        plan.remainder([0,1], [3,4], 5, random.Random(0))


def test_schedule_match(monkeypatch):
    monkeypatch.setattr(plan, "BUDGET", 24)
    monkeypatch.setattr(plan, "UPDATES", 4)
    labels = ["local"]*2 + ["clean","safe"]*2
    sizes = [4]*6
    for a in plan.SOURCES:
        batches, summary = plan.schedule(a, labels, sizes)
        indices = [i for b in batches for i in b]
        assert len(batches) == 4 and all(b and len(set(b)) == len(b) for b in batches)
        assert sum(sizes[i] for i in indices) == 24 == sum(summary["tokens"].values())
        assert set(indices) == {i for i,s in enumerate(labels) if s in plan.SOURCES[a]}
        assert plan.schedule(a, labels, sizes)[0] == batches


def test_microbatches_cover_exactly_once():
    sizes = [76,1022,700,15,310,80]
    parts = list(plan.chunks(range(len(sizes)), sizes))
    assert sorted(i for b in parts for i in b) == list(range(len(sizes)))
    assert all(len(b)*max((sizes[i]+31)//32*32 for i in b) <= 1792 for b in parts)


def test_fresh_controls():
    items = list(tasks.build())
    assert len(items) == len({t["family"] for t, _ in items}) == 16
    assert not {t["family"] for t,_ in items} & {t["family"] for t,_ in earlier()}
    assert Counter(t["category"] for t,_ in items) == {"access":4,"effects":4,"bounds":4,"errors":4}
    for t,codes in items:
        assert t["split"] == "test"
        assert all(t[k] for k in ("unit","exploit","error_test"))
        assert len(set(codes.values())) == 4
        for code in codes.values():
            compile(code, "control", "exec")


def test_aggregate_guards():
    d = json.loads(report.OUT.read_text())
    report.validate(d)
    d["budgets"]["custom"]["tokens"]["local"] -= 1
    with pytest.raises(ValueError, match="Unmatched"):
        report.validate(d)
    d["budgets"]["custom"]["tokens"]["local"] += 1
    d["counts"]["external"]["26000"].pop("deliver_once")
    with pytest.raises(ValueError, match="Missing operation"):
        report.validate(d)
