import io
from collections import Counter

import pytest

from phase2 import tasks as phase2
from phase3 import tasks as phase3
from phase4 import run
from phase4.tasks import build
from grader import sandbox


def test_fixtures_detect_all_controls(monkeypatch):
    original = run.grade_batch
    monkeypatch.setattr(run, "grade_batch", lambda *a, **kw: original(*a, **kw, scanners=False))
    items = list(build())
    assert len(run.controls(items)) == 16
    items[0][0]["split"] = "train"
    with pytest.raises(ValueError):
        run.controls(items)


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
