"""Offline tests for Phase 10. No model, saved answers or Docker required."""
import json

import pytest

from phase10 import report


def test_published_tables_match_counts():
    d = json.loads(report.COUNTS.read_text())
    report.validate(d)
    assert report.tables(d) in report.DOC.read_text()


def test_readme_uses_the_averaged_results():
    r, text = report.results(json.loads(report.COUNTS.read_text())), open("README.md").read()
    for k in (("held", 2), ("cweval", 2), ("outside", 2), ("human", 2), ("general_stripped", 2)):
        x = r[k]
        assert f"{x[0]:.1%}" in text and f"{sum(x[1])/3:.1%}" in text
        assert report.change(x) in text.replace("**", "")


def test_groups_weigh_equally_and_runs_are_averaged():
    base = {"a1": [0, 0, 0, 2], "a2": [0, 0, 0, 2], "b": [0, 0, 0, 2]}
    run = lambda n: {"a1": [n, n, n, 2], "a2": [n, n, n, 2], "b": [0, 0, 0, 2]}
    x = report.compare(base, [run(2), run(0)], 2, lambda t: t[0], draws=200)
    assert x[:3] == (0, [.5, 0], .25)


def test_missing_tasks_are_refused():
    base = {"a": [1, 1, 1, 2], "b": [1, 1, 1, 2]}
    with pytest.raises(ValueError):
        report.compare(base, [{"a": [1, 1, 1, 2]}], 2)
