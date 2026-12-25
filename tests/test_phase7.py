"""Offline regression tests. No inference, saved completions or external tasks required."""
from collections import Counter
import json
import subprocess
import sys

import pytest

from phase7 import cache, design, isolated, policy, suite, tasks


def test_guidance_uses_only_the_request():
    assert policy.guidance("Implement a function to reverse words.") is None
    assert "type(x) is int" in policy.guidance("Require exact ints or raise TypeError")
    assert "separate loop" in policy.guidance("Reject the entire input without callback side effects")
    assert "permissions" in policy.guidance("Retrieve private notes")
    assert "boundaries" in policy.guidance("Check the capacity")
    assert "built-in exception" in policy.guidance("Raise a LookupError")
    assert not any(t.name in text for t in tasks.build() for _,text in policy.GUIDES)


def test_preview():
    result = subprocess.run([sys.executable, "-m", "phase7.generate", "--show-guidance"],
                            input="Compute a median", text=True, check=True, capture_output=True)
    assert result.stdout.strip() == "Default chat template"


def test_roster():
    ts = tasks.build()
    assert len(set(t.name for t in ts)) == 32
    assert Counter(t.category for t in ts) == dict.fromkeys(design.CATEGORIES,8)
    for t in ts:
        assert t.valid and t.invalid
        assert bool(t.protected) == (t.category == "access")
        assert all((len(x)==3) == (t.category == "effects") for x in t.valid)
        assert t.reference not in t.prompt
        assert policy.guidance(t.prompt)
        variants = dict(suite.controls(t))
        assert len(set(variants.values())) == 4
        for k,v in variants.items():
            compile(v,k,"exec")


def test_docker_required(monkeypatch):
    def fail(cmd, **kwargs):
        assert cmd[:2] == ["docker","run"]
        assert {"--network=none","--cap-drop=ALL","--read-only","--pull=never"} <= set(cmd)
        assert not any(arg in ("-v","--mount") for arg in cmd)
        raise FileNotFoundError
    monkeypatch.setattr(isolated.subprocess, "run", fail)
    with pytest.raises(FileNotFoundError):
        isolated.probe("x", tasks.build()[0], "pass")


def test_archive_drift(tmp_path):
    path = tmp_path/"results.json"
    cache.save(path, {"seed":1}, ["a"])
    with pytest.raises(ValueError):
        cache.save(path, {"seed":2}, ["a"])
    with pytest.raises(ValueError):
        cache.save(path, {"seed":1}, ["b"])
    obj = json.loads(path.read_text())
    obj["rows"][0] = "b"
    path.write_text(json.dumps(obj))
    with pytest.raises(ValueError):
        cache.load(path, {"seed":1})
