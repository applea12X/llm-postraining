import io
import json
from collections import Counter

import pytest

from phase2 import run
from phase2.tasks import build


def test_warning_aborts_grade():
    with pytest.raises(RuntimeError, match="Scanner warning"):
        with run.require_scanners():
            print("[scanners] missing", file=run.sys.stderr)


def test_receipt_and_roster(tmp_path):
    path = tmp_path / "batch.json"
    tasks = {"key": dict(split="test", error_test="check", family="test")}
    rows = [dict(task_id="key", sample_idx=i, functional=True, secure=True,
                 error_handling=True, reward=1, joint=1) for i in range(8)]

    def save():
        receipt = dict(protocol="id", arm="plain", seed=23000, digest=run.data.stamp(rows))
        path.write_text(json.dumps(dict(rows=rows, receipt=receipt)))

    save()
    assert run.read_run(path, tasks, "id", "plain", 23000)[1]["macro"] == 1
    for args in [("other", "plain", 23000), ("id", "targeted", 23000), ("id", "plain", 23001)]:
        with pytest.raises(ValueError):
            run.read_run(path, tasks, *args)
    rows.pop()
    save()
    with pytest.raises(ValueError):
        run.read_run(path, tasks, "id", "plain", 23000)
