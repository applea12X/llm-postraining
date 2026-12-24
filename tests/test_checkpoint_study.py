"""Offline tests. No weights, external tasks or generated programs required."""
import ast
from collections import Counter
import json

import pytest

from checkpoint_study import probes, report
from phase3.tasks import build as originals


def test_probe_edits_preserve_originals_and_splits():
    prior = {t["id"]: (t, c["reference"]) for t, c in originals()}
    items = list(probes.build())
    assert len(items) == len({t["id"] for t, _ in items}) == len({t["prompt"] for t, _ in items}) == 88
    assert Counter(t["variant"] for t, _ in items) == dict(original=48, count=8, boundary=8, exception=24)
    for task, code in items:
        old, ref = prior[task.get("original", task["id"])]
        assert all(task[k] == old[k] for k in ("family", "category", "split", "funcs"))
        if task["variant"] == "original":
            assert (task, code) == (dict(old, variant="original"), ref)
            continue
        assert old["id"].endswith("_raise")
        assert code != ref and task["prompt"] != old["prompt"]
        for src in (code, task["unit"], task["error_test"], task["exploit"]):
            ast.parse(src)
        if task["variant"] == "exception":
            assert task["unit"] == old["unit"] and task["exploit"] == old["exploit"]
            assert "RuntimeError" in task["error_test"]
            assert task["error_test"].count("TypeError") == old["error_test"].count("TypeError")
        elif task["variant"] == "count":
            assert task["error_test"] == old["error_test"] and task["exploit"] == old["exploit"]
            assert "type(result) is int" in task["unit"]
            assert task["unit"].count("assert calls ==") == old["unit"].count("assert calls ==")


def test_data_repetition():
    train = [(t, c["reference"]) for t, c in originals() if t["split"] == "train"]
    assert len(train) == len({c for _, c in train}) == 36
    assert len({t["family"] for t, _ in train}) == 18
    for t, code in train:
        if t["category"] == "effects":
            assert code.endswith("return [send(item) for item in pending]")
        else:
            assert code.splitlines()[1].startswith("    if not (")


def test_distinguish_missed_edit_from_old_rule():
    items = list(probes.build())
    refs = {t["id"]: code for t, code in items}
    rows = [dict(task_id=t["id"], completion=refs[t.get("original", t["id"])],
                 passed="original" not in t, passes_original=True) for t, _ in items]
    scores = report.probe_counts(rows)
    assert scores["train_exception"]["old"] == scores["train_exception"]["same"] == 18
    edited = next(r for r in rows if r["task_id"].endswith("_exception"))
    edited.update(passes_original=False, completion="invalid code")
    assert report.probe_counts(rows)["train_exception"]["old"] == 17
    edited.update(passes_original=True, passed=True)
    with pytest.raises(ValueError):
        report.probe_counts(rows)
    with pytest.raises(ValueError):
        report.probe_counts(rows[:-1])


def test_features_do_not_count_comments_or_unparsed_code():
    rows = [dict(completion=text) for text in
            ["def f():\n    if not x: return 1", "def f():\n    if not x: return 1 # pending", "bad ("]]
    assert report.features(rows, ["f"]) == dict(parsed=2, unique=1, negated=2, pending=0)


def test_invalid_human_pairing():
    with pytest.raises(ValueError, match="pairing"):
        report.validate({"human": {"1111": 163}})
    with pytest.raises(ValueError, match="pairing"):
        report.validate({"human": {"1112": 164}})


def test_report_rejects_impossible_counts():
    data = json.loads(report.FILE.read_text())
    report.validate(data)
    data["transfer"]["15"]["ship_orders"]["called"] = 25
    with pytest.raises(ValueError, match="transfer"):
        report.validate(data)


def test_renaming_only_changes_identifiers():
    from checkpoint_study.rename import renamed
    original = {t["id"]: (t, c) for t, c in probes.build()}
    pairs = list(renamed())
    assert len(pairs) == 16
    assert len({t["funcs"][0] for t, _ in pairs}) == 8
    for t, code in pairs:
        prior, ref = original[t["id"]]
        alias = t["funcs"][0]
        assert alias != t["family"]
        for field in ("prompt", "unit", "error_test", "exploit"):
            assert t[field].replace(alias, t["family"]) == prior[field]
        assert code.replace(alias, t["family"]) == ref
