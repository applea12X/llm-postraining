"""Public reconciliation checks. No saved answers, Docker or models required."""
import csv
import json

import pytest

from phase5 import report as original
from phase5.plan import ARMS, SEEDS
from phase6 import replay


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
