import io
import json
from collections import Counter

import pytest

from phase2 import report, run
from phase2.tasks import build


def test_roster_and_design():
    items = list(build())
    names = [t["family"] for t, _ in items]
    assert len(names) == len(set(names)) == 16
    assert Counter(t["category"] for t, _ in items) == dict(bounds=4, access=4, types=4, effects=4)
    assert all(t["split"] == "test" and t["unit"] and t["exploit"] and t["error_test"] for t, _ in items)
    assert all(set(c) == {"wrong_value", "wrong_error", "unsafe", "reference"} for _, c in items)
    assert set(report.LABELS) == set(run.ARMS)
    assert report.SEEDS == run.SEEDS and run.TEST_N == 8
    assert run.ARMS["frozen"] == ("1.5B", None)
    assert run.ARMS["plain"] == ("7B", None)
    assert run.ARMS["generic"][1] != run.TARGETED
    assert run.TARGETED in report.DOC.read_text()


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


def test_aggregate_counts_and_paired_direction():
    lines = [",".join(report.HEADER)]
    for t, _ in build():
        for label in report.LABELS:
            for seed in report.SEEDS:
                n = 6 if label == "targeted" else 4
                lines.append(f"{label},{seed},{t['family']},8,8,8,{n},{n},8,0")

    def parse(values):
        return report.parse(io.StringIO("\n".join(values)))

    table = report.render(*parse(lines))
    assert "288/384" in table
    assert "+25.00 to +25.00 | 16 / 0 / 0" in table
    for tampered in (lines[:-1], lines + [lines[-1]], [*lines[:-1], lines[-1][:-1] + "9"]):
        with pytest.raises(ValueError):
            parse(tampered)
