"""Offline checks. Never load the actual policy or write training artifacts."""
from collections import Counter
import random
from types import SimpleNamespace

import mlx.core as mx
import pytest

from experiment_v2 import compare, data, policy, tasks, train
from grader.grade import grade_batch
from tests.test_rl import Fixed


def sample(k, reward, idx=0):
    return dict(task_id=k, sample_idx=idx, functional=True, secure=bool(reward),
                error_handling=None, joint=reward, completion=f"def f(): return {reward}")


def test_new_controls_and_pagination():
    items = list(tasks.additions()) + [(t, cs) for t, cs in tasks.previous() if t["family"] == "page_items"]
    assert len({t["family"] for t, _ in tasks.expanded()}) == 30
    assert len({t["id"] for t, _ in items}) == len(items)
    candidates = [dict(task_id=t["id"], completion=code, kind=k) for t, cs in items for k, code in cs.items()]
    grades = grade_batch(candidates, {t["id"]: t for t, _ in items}, scanners=False)
    data.check_controls(items, grades)
    assert sum(g["kind"] == "divisibility" for g in grades) == 2
    with pytest.raises(ValueError):
        data.check_controls(items, grades[:-1])


def test_family_prompt_and_entry_point_split():
    ts = {t["id"]: t for t, _ in tasks.additions()}
    data.validate_split(ts)
    a = next(t for t in ts.values() if t["split"] == "train")
    b = next(t for t in ts.values() if t["split"] == "valid")
    for key in ("family", "funcs", "prompt"):
        with pytest.raises(ValueError):
            data.validate_split({a["id"]: a, b["id"]: {**b, key: a[key]}})


def test_screen_routes_and_rejections():
    ts = {k: dict(split="train", family=k, prompt=k, category="bounds", origin="legacy") for k in "abc"}
    samples = [sample(k, r, i) for k, vals in zip("abc", [[1]*4, [0]*4, [1,0,0,0]])
               for i, r in enumerate(vals)]
    samples[-1].update(functional=False, completion="def f(): return 2")
    refs = {k: "def f(): return 3" for k in ts}
    sft, pairs, routes = data.assemble(ts, refs, samples)
    assert routes == {"a": "solved", "b": "unsolved", "c": "mixed"}
    assert len(sft) == 2 and len(pairs) == 3
    assert pairs[0]["chosen"] == refs["b"] and pairs[-1]["chosen"] == sample("c", 1)["completion"]
    assert pairs[-1]["reason"] == "functional"
    assert data.reason(dict(functional=True, secure=True, error_handling=False)) == "error_handling"
    for change in [dict(step=1), dict(joint=0), dict(error_handling=False)]:
        with pytest.raises(ValueError):
            data.assemble(ts, refs, [{**samples[0], **change}] + samples[1:])
    with pytest.raises(ValueError):
        data.assemble(ts, refs, samples[:-1])
    ts["a"]["split"] = "valid"
    with pytest.raises(ValueError):
        data.assemble(ts, refs, samples)


def test_mixed_category_gate_and_training_only():
    ts = {k: dict(split="train", family=k, category=k, origin="new") for k in data.TARGETS}
    routes = dict.fromkeys(ts, "mixed")
    assert len(policy.mixed_pool(ts, routes)) == 3
    with pytest.raises(ValueError):
        policy.mixed_pool(ts, dict(routes, bounds="solved"))
    ts["bounds"]["split"] = "valid"
    with pytest.raises(ValueError):
        policy.mixed_pool(ts, routes)


def test_bounded_resampling_and_skip():
    pool = [dict(task_id=str(i), family=str(i), lane="legacy") for i in range(8)]

    def flat(batch):
        return [[sample(x["task_id"], 1)]*policy.GROUP for x in batch]

    groups, draws = policy.collect_groups(pool, flat, random.Random(1), Counter())
    assert not groups and len(draws) == policy.MAX_DRAWS
    assert train.policy_update(None, None, None, None, {}, groups) == {"skipped": True}
    calls = []

    def varied(batch):
        calls.append(1)
        result = flat(batch)
        if len(calls) > 1:
            for group in result:
                group[0] = sample(group[0]["task_id"], 0)
        return result

    groups, draws = policy.collect_groups(pool, varied, random.Random(1), Counter())
    assert len(draws) == 2*policy.GROUPS and len(groups) == policy.GROUPS
    for gg in groups:
        adv = train.rl.advantages([data.binary(x) for x in gg], policy.GROUP)
        assert all((a > 0) == bool(x["joint"]) for a, x in zip(adv, gg))


def test_balanced_reproducible_and_rare_class_cap():
    rows = [dict(task_id=i, family=i, reason="security" if i else "error_handling") for i in range(12)]
    def batches():
        rng, counts = random.Random(11), Counter()
        return [policy.balanced(rows, 4, rng, counts, "reason") for _ in range(40)]
    result = batches()
    assert batches() == result
    assert all(len({x["family"] for x in batch}) == 4 for batch in result)
    counts = Counter(x["family"] for batch in result for x in batch)
    assert max(counts.values()) - min(counts.values()) <= 3


def test_macro_selection_and_incomplete_scores():
    ts = {k: dict(split="valid", family=f) for k, f in zip("abc", "aab")}
    rows = [sample(k, int(k != "c")) for k in ts]
    s = policy.scores(rows, ts, "valid", 1)
    assert s["macro"] == .5 and s["joint"] == 2
    history = dict.fromkeys(policy.STEPS, s)
    assert policy.select(history) == 0
    history[20] = dict(macro=.6)
    assert policy.select(history) == 20
    with pytest.raises(ValueError):
        policy.select({20: s})
    for bad in (rows[:-1], rows + rows[:1], [dict(rows[0], sample_idx=1)] + rows[1:]):
        with pytest.raises(ValueError):
            policy.scores(bad, ts, "valid", 1)


def test_offline_and_online_gradients_without_updating_weights(monkeypatch):
    model = Fixed()
    before = model.table
    ref = train.rl.snapshot(model)
    monkeypatch.setattr(train, "chat_ids", lambda *a: [1, 2])
    tok = SimpleNamespace(eos_token_id=6, encode=lambda text, **kw: [int(text)])
    inspected = []
    def inspect(model, opt, grads):
        assert mx.allclose(model.table, before)
        assert 0 < (grads["table"]**2).sum().item() < 100
        inspected.append(1)
        return 1
    monkeypatch.setattr(train, "apply", inspect)
    rows = [dict(prompt="p", task_id="x", family="a", chosen="3", rejected="4")]
    for method in ("sft", "dpo"):
        assert train.offline_update(method, model, tok, None, ref, rows)["loss"] > 0
    group = [dict(sample("x", i%2), ids=[3+i%2, 6]) for i in range(policy.GROUP)]
    result = train.policy_update(model, tok, None, ref, {"x": {"prompt": "p"}}, [group])
    assert result["kl"] == pytest.approx(0.0) and len(inspected) == 3
    assert mx.allclose(model.table, before)


def test_comparison_and_overwrite_guard(tmp_path, monkeypatch):
    score = dict(macro=.5, joint=1, answers=2, functional=2, secure=1, error_handling=1, error_assessed=2)
    records = [dict(method=m, seed=s, scores=score, step=0)
               for m in ("contracts", *policy.METHODS) for s in policy.SEEDS]
    assert "+0.0" in compare.report(records)
    with pytest.raises(ValueError):
        compare.report(records[1:])
    monkeypatch.setattr(data, "ADAPTERS", tmp_path)
    (tmp_path / "dpo/0").mkdir(parents=True)
    with pytest.raises(FileExistsError):
        train.train("dpo", 0)
    with pytest.raises(ValueError):
        train.train("../contracts", 0)


@pytest.mark.parametrize("winner", [0, 20])
def test_selection_receipt_and_tamper_detection(tmp_path, monkeypatch, winner):
    # Fake the model, grading and all updates. Exercise the real artifact writer and verifier.
    for attr in ("ADAPTERS", "RESULTS", "DATA", "INIT"):
        monkeypatch.setattr(data, attr, tmp_path / attr)
    data.INIT.mkdir()
    data.DATA.mkdir()
    (data.DATA / "manifest.json").write_text("{}")
    (data.INIT / "adapters.safetensors").write_bytes(b"frozen")
    (data.INIT / "adapter_config.json").write_text("{}")
    monkeypatch.setattr(data, "WEIGHTS", data.digest(data.INIT / "adapters.safetensors"))
    tasks_ = {k: dict(split="train", family=k, category=k, origin="new") for k in data.TARGETS}
    tasks_["held"] = dict(family="novel", split="valid")
    sft = [dict(task_id=k, family=k, category=k) for k in data.TARGETS]
    monkeypatch.setattr(data, "load", lambda: (tasks_, sft, [], dict.fromkeys(data.TARGETS, "mixed")))
    monkeypatch.setattr(train.rl, "load_policy", lambda: (None, None))
    monkeypatch.setattr(train.rl, "snapshot", lambda model: None)
    monkeypatch.setattr(train.rl, "save", lambda model, filename, path: (path / filename).write_text(filename))
    monkeypatch.setattr(train, "offline_update", lambda *args: {})
    steps = iter(policy.STEPS)
    def evaluate(model, tok, tasks, split, n, seed):
        step = next(steps)
        rows = [sample("held", int(winner and step >= winner), i) for i in range(n)]
        return rows, policy.scores(rows, tasks, split, n)
    monkeypatch.setattr(train, "evaluate", evaluate)
    train.train("sft", 0)
    folder, record = compare.verify_arm("sft", 0, tasks_)
    assert record["kept_step"] == winner
    (folder / "adapters.safetensors").write_bytes(b"tampered")
    with pytest.raises(ValueError):
        compare.verify_arm("sft", 0, tasks_)


def test_fresh_groups_target_categories_before_family_frequency():
    rows = [dict(lane="legacy", task_id=str(i), family=str(i)) for i in range(40)]
    rows.extend(dict(lane=k, task_id=k + str(i), family=k + str(i)) for k in data.TARGETS for i in range(3))
    rng, counts = random.Random(1), Counter()
    draws = [x for _ in range(40) for x in policy.balanced(rows, 6, rng, counts, "lane")]
    assert set(Counter(x["lane"] for x in draws).values()) == {60}


def test_step_zero_cache_scoped_to_seed_and_dataset(tmp_path, monkeypatch):
    monkeypatch.setattr(data, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(data, "INIT", tmp_path)
    (tmp_path / "adapter_config.json").write_text("{}")
    ts = {"v": dict(split="valid", family="only")}
    calls = []

    def generate(model, tok, tasks, split, n, seed):
        calls.append(seed)
        rows = [sample("v", 1, i) for i in range(n)]
        return rows, policy.scores(rows, tasks, split, n)

    monkeypatch.setattr(train, "evaluate", generate)
    for seed, manifest in [(0, "a"), (0, "a"), (1, "a"), (1, "b")]:
        train.initial_validation(None, None, ts, seed, manifest)
    assert calls == [12000, 12001, 12001]
    for receipt in (data.RESULTS / "frozen_validation").glob("*.json"):
        receipt.write_text(receipt.read_text().replace('"joint": 1,', '"joint": 0,'))
    with pytest.raises(ValueError, match="cache"):
        train.initial_validation(None, None, ts, 0, "a")


def test_pipelined_grading_preserves_generation_order(monkeypatch):
    ts = {str(i): dict(split="valid", family=str(i), prompt=str(i)) for i in range(12)}
    model = SimpleNamespace(eval=lambda: None, train=lambda: None)
    monkeypatch.setattr(train, "chat_ids", lambda tok, p: [int(p)])
    batches = []

    def generate(model, tok, prompts, **kwargs):
        batches.append(len(prompts))
        return SimpleNamespace(texts=[str(p[0]) for p in prompts])

    def grade(chunk, subset, workers):
        assert workers == train.WORKERS
        assert all(g["completion"] == g["task_id"] for g in chunk)
        return [dict(sample(g["task_id"], 1, g["sample_idx"]), reward=1) for g in chunk]

    monkeypatch.setattr(train, "batch_generate", generate)
    monkeypatch.setattr(train, "grade_batch", grade)
    rows, score = train.evaluate(model, None, ts, "valid", 3, 42)
    assert batches == [32, 4]
    assert score["macro"] == 1
    assert [(r["task_id"], r["sample_idx"]) for r in rows] == [(k, i) for k in sorted(ts) for i in range(3)]


def test_queue_verifies_all_arms_before_comparing(tmp_path, monkeypatch):
    from experiment_v2 import queue

    monkeypatch.setattr(data, "ADAPTERS", tmp_path)
    monkeypatch.setattr(data, "load", lambda: ({}, [], [], {}))
    cached = tmp_path / "sft/0/training.json"
    cached.parent.mkdir(parents=True)
    cached.touch()
    calls = []
    verified = []

    def fake_run(cmd, check):
        assert check
        if cmd[-1] == "experiment_v2.compare":
            assert len(verified) == 9
        calls.append(cmd)

    def verify(method, seed, tasks):
        verified.append((method, seed))
        return None, dict(kept_step=0)

    monkeypatch.setattr(queue.subprocess, "run", fake_run)
    monkeypatch.setattr(queue, "verify_arm", verify)
    queue.run()
    assert verified == [(m, s) for s in policy.SEEDS for m in policy.METHODS]
    assert [(c[-3], int(c[-1])) for c in calls[:-1]] == verified[1:]
    assert calls[-1][-1] == "experiment_v2.compare"
