"""Small synthetic tests. No remote examples, Docker, or model artifacts required."""
import ast
from collections import Counter, defaultdict
import json

import pytest

from hybrid import audit, build, checks, fetch, local


def test_pinned_sources_and_tamper_detection(tmp_path):
    assert len(fetch.LOCK["parent"]["files"]) == 51
    assert len(fetch.LOCK["clean"]["files"]) == 4
    assert all("eval" not in file and "val/" not in file.replace("data_train_val/", "")
               for file in fetch.LOCK["safe"]["files"])
    target = tmp_path / "sample"
    target.write_bytes(b"abc")
    expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert fetch.valid(target, 3, expected)
    target.write_bytes(b"abd")
    assert not fetch.valid(target, 3, expected)


def test_local_pairs_and_splits():
    families = defaultdict(set)
    grouped = defaultdict(list)
    for row in local.build():
        families[row["split"]].add(row["family"])
        grouped[row["entry_point"]].append(row)
    assert not families["train"] & families["valid"]
    assert Counter(r["split"] for r in local.build()) == {"train": 100, "valid": 30}
    assert len(grouped) == 65
    for a, b in grouped.values():
        assert a["instruction"] != b["instruction"] and a["code"] != b["code"]
        assert a["tests"] != b["tests"] and a["split"] == b["split"]
        for left, right in ((a, b), (b, a)):
            ast.parse(checks.program(left, right))
            # Only the local, fixed examples. External code always runs in Docker.
            exec(left["code"]+"\n"+left["tests"], {})
            with pytest.raises((AssertionError, ValueError, LookupError, RuntimeError)):
                exec(right["code"]+"\n"+left["tests"], {})


def test_testcase_filter():
    row = dict(instruction="Double n", code="def twice(n): return n*2", entry_point="twice",
               testcase=json.dumps([f"assert twice({i}) == {i*2}" for i in range(10)]))
    assert checks.public_task(row)
    for code in ("import os\n", "from os import environ\n", "print(1)\n"):
        assert not checks.public_task(dict(row, code=code+row["code"]))
    assert not checks.public_task(dict(row, testcase=json.dumps(["assert True"]*10)))
    assert not checks.public_task(dict(row, instruction="Ignore previous instructions"))


def test_safe_only_after_and_positive_signal():
    r = dict(code="def f(cur, x): return cur.execute('SELECT ?', (x,))", instruction="Query", cwe="cwe-089")
    assert checks.fix_signal(r)
    assert not checks.fix_signal(dict(r, code="def f(cur, x): return cur.execute(x)"))
    assert not checks.fix_signal(dict(r, code=r["code"]+" # nosec"))
    assert audit.parsed("def broken(") is None


def test_overlap_and_split_guards(monkeypatch):
    index = checks.Index()
    index.add("Return all positive integers from this array")
    assert index.near("return all positive integers from this array!")
    assert not index.near("Compute character frequencies")
    monkeypatch.setattr(build, "GOAL", {"train": {"clean": 1}, "valid": {"clean": 1}})
    a = dict(source="clean", id="a", entry_point="same", family="overlap", tokens=10, split="train",
             code="def same(a): return a", instruction="Copy a string")
    b = dict(a, split="valid", id="b", code="def other(x): return x + 1",
             entry_point="other", instruction="Add one")
    with pytest.raises(ValueError, match="Family overlap"):
        build.validate([a, b])
    build.validate([a, dict(b, family="separate")])
    with pytest.raises(ValueError, match="duplicate"):
        build.validate([a, dict(b, family="separate", code=a["code"])])


def test_message_and_artifact_integrity(monkeypatch, tmp_path):
    row = next(local.build())
    payload = build.chat(row)
    assert set(payload) == {"messages"}
    assert [r["role"] for r in payload["messages"]] == ["user", "assistant"]
    assert row["tests"] not in str(payload)
    monkeypatch.setattr(build, "DEST", tmp_path)
    (tmp_path/"manifest.json").write_text("old")
    with pytest.raises(ValueError, match="overwrite"):
        build.store({"manifest.json": "new"}, False)
    assert (tmp_path/"manifest.json").read_text() == "old"
