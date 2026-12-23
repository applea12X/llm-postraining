"""Loss, reward and data-isolation checks for DPO and GRPO. No model weights needed."""
import json
import math
from types import SimpleNamespace

import mlx.core as mx
import mlx.nn as nn
import pytest

import rl_train as rl


class Fixed(nn.Module):
    """Logits depend only on the current token, so expected values can be computed by hand."""
    args = SimpleNamespace(tie_word_embeddings=False)

    def __init__(self, vocab=7):
        super().__init__()
        mx.random.seed(1)
        self.table = mx.random.normal((vocab, vocab))

    def model(self, x):
        return self.table[x]

    def lm_head(self, hidden):
        return hidden


PAIRS = [([1, 2], [3, 4]), ([5], [6, 1, 2])]


def test_logps_cover_exactly_the_answer_tokens():
    model = Fixed()
    batch = rl.collate(PAIRS, multiple=8)
    got = rl.token_logps(model, *batch).sum(axis=1).tolist()
    logp = nn.log_softmax(model.table, axis=-1)
    want = [logp[2, 3] + logp[3, 4], logp[5, 6] + logp[6, 1] + logp[1, 2]]
    assert batch[2].sum(axis=1).tolist() == [2, 3]
    assert got == pytest.approx([w.item() for w in want], abs=1e-5)


def test_dpo_starts_at_log2_and_step_raises_margin():
    model = Fixed()
    batch = rl.collate(PAIRS)
    ref = rl.token_logps(model, *batch).sum(axis=1)
    mx.eval(ref)
    (loss, margin), grads = nn.value_and_grad(model, rl.dpo_loss)(model, batch, ref, 0.1)
    assert loss.item() == pytest.approx(math.log(2), abs=1e-5)
    model.table = model.table - 0.5 * grads["table"]
    assert rl.dpo_loss(model, batch, ref, 0.1)[1].item() > margin.item()


def test_grpo_step_moves_toward_the_rewarded_answer():
    model = Fixed()
    batch = rl.collate(PAIRS)
    old = rl.token_logps(model, *batch)
    mx.eval(old)
    adv = mx.array([1.0, -1.0])
    grad = nn.value_and_grad(model, rl.grpo_loss)
    (_, kl), grads = grad(model, batch, old, old, adv, 0.2, 0.04)
    fresh = grad(model, batch, None, old, adv, 0.2, 0.04)[1]
    assert mx.allclose(fresh["table"], grads["table"], atol=1e-6)
    assert kl.item() == pytest.approx(0, abs=1e-6)
    model.table = model.table - 0.1 * grads["table"]
    change = (rl.token_logps(model, *batch) - old).sum(axis=1).tolist()
    assert change[0] > 0 > change[1]


def test_equal_rewards_give_no_policy_gradient():
    assert rl.advantages([1, 1, 0, 0, 0, 1], 2) == [0, 0, 0, 0, -1, 1]


def test_partial_credit_requires_working_code():
    def g(functional, secure, errors, reward=0):
        return dict(functional=functional, secure=secure, error_handling=errors, reward=reward)
    assert rl.shaped_reward(g(False, True, True)) == 0
    assert rl.shaped_reward(g(True, True, None, 1)) == 1
    assert 0 < rl.shaped_reward(g(True, False, None)) < rl.shaped_reward(g(True, True, False)) < 1


def test_pool_rejects_a_held_out_family(tmp_path, monkeypatch):
    monkeypatch.setattr(rl, "OUT", tmp_path)
    monkeypatch.setattr(rl, "load_tasks", lambda **kw: {k: dict(split="train") for k in "ab"})
    row = lambda k, f: dict(task_id=k, family=f)
    manifest = {"sft/train": dict(rows=[row("a", "x")]), "dpo/train": dict(rows=[row("a", "x")]),
                "sft/valid": dict(rows=[row("b", "y")]), "dpo/valid": dict(rows=[])}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    assert list(rl.training_pool()) == ["a"]
    manifest["dpo/valid"]["rows"] = [row("b", "x")]
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Held-out"):
        rl.training_pool()
