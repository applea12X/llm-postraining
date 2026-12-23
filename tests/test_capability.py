import json

import pytest

from experiment_v2 import capability as cap
from experiment_v2.capability_report import differences, summarize


def test_matching_settings_and_prompts(tmp_path, monkeypatch):
    monkeypatch.setattr(cap.data, "DATA", tmp_path)
    (tmp_path / "manifest.json").write_text("{}")
    for seed in cap.SEEDS:
        frozen = cap.protocol("contracts", seed)
        assert frozen["weights"] == cap.data.WEIGHTS and frozen["step"] == 0
        for label in cap.ARMS:
            spec = cap.protocol(label, seed)
            assert all(spec[k] == frozen[k] for k in ("generation", "seed", "samples", "manifest", "split"))
            assert spec["sampling_seed"] == 22000 + seed and spec["adapter"] is None
            assert spec["system"] == (cap.SYSTEMS["secure"] if label.endswith("_secure") else None)
    with pytest.raises(ValueError):
        cap.protocol("small", 99)


def test_equal_family_weight_and_paired_sign():
    tasks = {k: dict(family=f) for k, f in zip("abc", "xxy")}
    def rates(vals):
        return summarize([dict(task_id=k, functional=v, secure=v, error_handling=v, joint=v)
                          for k, v in zip(tasks, vals)], tasks)
    delta, bounds = differences(rates([1,1,0]), rates([1,1,1]), "joint")
    assert delta == .5 and bounds == [0, 1]


def test_fail_closed_on_prompt_or_answer_change(tmp_path, monkeypatch):
    monkeypatch.setattr(cap, "OUT", tmp_path)
    monkeypatch.setattr(cap.data, "DATA", tmp_path)
    (tmp_path / "manifest.json").write_text("{}")
    path, receipt = cap.paths("small", 0)
    tasks = dict(k=dict(family="f", split="test", error_test="yes"))
    rows = [dict(task_id="k", sample_idx=i, functional=True, secure=True, error_handling=True,
                 joint=1, reward=1) for i in range(cap.TEST_N)]
    path.write_text("".join(json.dumps(row)+"\n" for row in rows))
    meta = dict(**cap.protocol("small", 0), sha256=cap.data.digest(path))
    receipt.write_text(json.dumps(meta))
    assert cap.read_run("small", 0, tasks)[1]["macro"] == 1
    receipt.write_text(json.dumps(dict(meta, system="changed")))
    with pytest.raises(ValueError):
        cap.read_run("small", 0, tasks)
    receipt.write_text(json.dumps(meta))
    path.write_text("")
    with pytest.raises(ValueError):
        cap.read_run("small", 0, tasks)


def test_diagnostic_omits_only_true_calls():
    from experiment_v2.capability_diagnostic import omit_true
    from experiment_v2.tasks import additions, previous
    seen = set()
    for t, _ in [*previous(), *additions()]:
        if t["split"] != "test":
            continue
        for field in ("exploit", "error_test"):
            src = t[field]
            changed = omit_true(src)
            assert "True" not in changed
            assert [s for s in src.splitlines() if "lambda:" in s and "True" not in s] == [
                s for s in changed.splitlines() if "lambda:" in s]
            assert src.count("assert ") - changed.count("assert ") == src.count("True")
            compile(changed, "<diagnostic>", "exec")
            if changed != src:
                seen.add(t["family"])
    assert len(seen) == 10
    with pytest.raises(ValueError):
        omit_true("if True: pass")

def test_portable_snapshot(tmp_path, monkeypatch):
    monkeypatch.setenv("HF_HOME", str(tmp_path / "unused"))
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    folder = tmp_path / "models--Qwen--Qwen2.5-Coder-7B-Instruct/snapshots" / cap.REVISIONS["7B"]
    folder.mkdir(parents=True)
    for file in ("tokenizer.json", "tokenizer_config.json", "model.safetensors"):
        (folder / file).touch()
    (folder / "config.json").write_text('{"torch_dtype": "bfloat16"}')
    assert cap.snapshot("7B") == folder
    (folder / "config.json").write_text('{"torch_dtype": "float16"}')
    with pytest.raises(ValueError):
        cap.snapshot("7B")


def test_alternate_pins_are_required_and_validated(tmp_path):
    profile = tmp_path / "pins.json"
    for invalid in ({}, {"adapter": "a" * 64, "rollouts": "xyz"}):
        profile.write_text(json.dumps(invalid))
        with pytest.raises(ValueError):
            cap.data.source_pins(profile)
    profile.write_text(json.dumps({"adapter": "a" * 64, "rollouts": "b" * 64}))
    assert cap.data.source_pins(profile) == ("a" * 64, "b" * 64)


def test_fresh_inference_without_archive(tmp_path, monkeypatch):
    from experiment_v2 import replicate
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(replicate.sandbox, "USE_SANDBOX", True)
    monkeypatch.setattr(replicate.scanners, "_tool", lambda name: name)
    monkeypatch.setattr(cap, "snapshot", lambda size: tmp_path)
    monkeypatch.setattr(cap, "load_model", lambda *a, **kw: (None, None))
    calls = []

    def evaluate(model, tok, tasks, split, n, seed, system):
        assert len(tasks) == 27 and all(t["split"] == split == "test" for t in tasks.values())
        calls.append((system, seed))
        return [{"completion": "private"}], {"macro": 0.5}

    monkeypatch.setattr(cap, "evaluate", evaluate)
    out = tmp_path / "new"
    replicate.replicate("1.5B", out, check=True)
    assert not out.exists() and not calls
    replicate.replicate("1.5B", out)
    assert calls == [(system, s) for system in (None, cap.SYSTEMS["secure"]) for s in range(22000, 22003)]
    assert len(list(out.glob("*.json"))) == 7
    assert all("private" not in p.read_text() for p in out.iterdir())
    with pytest.raises(FileExistsError):
        replicate.replicate("1.5B", out)
    monkeypatch.setattr(replicate.sandbox, "USE_SANDBOX", False)
    with pytest.raises(RuntimeError, match="sandbox-exec"):
        replicate.replicate("7B", tmp_path / "blocked")
