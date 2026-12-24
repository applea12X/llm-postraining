import io
from collections import Counter

import pytest

from phase2 import tasks as phase2
from phase3 import tasks as phase3
from phase4 import report, run
from phase4.tasks import build
from grader import sandbox


def test_fresh_and_balanced():
    items = list(build())
    old = {t["family"] for t, _ in [*phase2.build(), *phase3.build()]}
    assert len({t["family"] for t, _ in items} - old) == 16
    assert all(t["split"] == "test" for t, _ in items)
    assert Counter(t["category"] for t, _ in items) == dict(effects=4, bounds=4, access=4, errors=4)
    assert run.SEEDS == report.SEEDS
    assert tuple(run.ARMS) == tuple(report.LABELS)
    assert run.ARMS == {"base": "7B", "sft": "7B", "frozen": "1.5B"}


def test_fixtures_detect_all_controls(monkeypatch):
    original = run.grade_batch
    monkeypatch.setattr(run, "grade_batch", lambda *a, **kw: original(*a, **kw, scanners=False))
    items = list(build())
    assert len(run.controls(items)) == 16
    items[0][0]["split"] = "train"
    with pytest.raises(ValueError):
        run.controls(items)


def test_callback_trace_checks_late_invalid_input():
    probes = report.callback_probes()
    assert len(probes) == 4
    for t, codes in build():
        if t["family"] in probes:
            for label, expected in [("reference", 0), ("unsafe", 1)]:
                status, log = sandbox.run_test(codes[label], probes[t["family"]])
                assert status == "pass" and log.strip().endswith(f"P4TRACE {expected}")


def test_tabulation_and_incomplete_groups():
    rows = [",".join(report.HEADER)]
    for t, _ in build():
        for arm in report.LABELS:
            for seed in report.SEEDS:
                passes = 6 if arm == "sft" else 4
                rows.append(f"{arm},{seed},{t['family']},8,8,8,{passes},{passes},0,0,0")

    def parse(lines):
        return report.parse(io.StringIO("\n".join(lines)))

    table = report.render(*parse(rows))
    assert "288/384" in table
    assert "+25.00 to +25.00 | 16 / 0 / 0" in table
    for changed in [rows[:-1], rows + rows[-1:], rows[:-1] + [rows[-1][:-1] + "1"]]:
        with pytest.raises(ValueError):
            parse(changed)


def test_fixed_step_and_receipt(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "ADAPTER", tmp_path)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    for name in ("adapter_config.json", "training.log", "adapters.safetensors", "0000045_adapters.safetensors"):
        (tmp_path / name).write_text("fixture")
    receipt = run.training_receipt("study")
    run.data.save_json(tmp_path / "trained.json", receipt)
    assert run.verify_trained("study") == run.data.stamp(receipt)
    with pytest.raises(ValueError):
        run.verify_trained("other")
    (tmp_path / "adapters.safetensors").write_text("replacement")
    with pytest.raises(ValueError):
        run.training_receipt("study")
    with pytest.raises(FileExistsError):
        run.train("study")
