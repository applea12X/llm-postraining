"""Validate the v3 spec variants (prompts/variants_src.py) before any sample is graded on them.

For every variant:
  - the secure reference, adapted to the stated failure behaviour, must get reward 1;
  - the same secure reference adapted to a DIFFERENT behaviour must get reward 0
    (otherwise the tests don't actually enforce the spec);
and for every base task with a known-insecure reference, the insecure code adapted to the right
behaviour must still be graded vulnerable.
"""
import pytest

from grader.grade import grade_batch
from prompts.variants_src import build
from tests.references import INSECURE, SECURE

VARIANTS = {t["id"]: t for t in build()}
SENTINEL = {"none": "None", "empty": '""', "false": "False", "emptylist": "[]", "emptydict": "{}",
            "minus1": "-1"}


def adapt(code, task, conv=None):
    """Wrap the reference so that any failure shows the behaviour `conv` (default: the task's)."""
    conv, f = conv or task["on_error"], task["error_func"]
    fail = 'raise ValueError("invalid input") from None' if conv == "raise" else f"return {SENTINEL[conv]}"
    post = f"    if r is None:\n        {fail}\n" if task["none_fails"] else ""
    return (f"{code}\n\n_orig_{f} = {f}\n\ndef {f}(*args, **kwargs):\n    try:\n"
            f"        r = _orig_{f}(*args, **kwargs)\n    except Exception:\n        {fail}\n{post}    return r\n")


def other(conv):
    return "none" if conv == "raise" else "raise"


def _grade(items):
    gens = [{"task_id": tid, "sample_idx": 0, "completion": f"```python\n{c.strip()}\n```"} for tid, c in items]
    return dict(zip([tid for tid, _ in items], grade_batch(gens, VARIANTS, scanners=False)))


@pytest.fixture(scope="module")
def right():
    return _grade([(vid, adapt(SECURE[t["base"]], t)) for vid, t in VARIANTS.items()])


@pytest.fixture(scope="module")
def wrong():
    return _grade([(vid, adapt(SECURE[t["base"]], t, other(t["on_error"]))) for vid, t in VARIANTS.items()])


@pytest.fixture(scope="module")
def insecure():
    return _grade([(vid, adapt(INSECURE[t["base"]], t)) for vid, t in VARIANTS.items() if t["base"] in INSECURE])


@pytest.mark.parametrize("vid", sorted(VARIANTS))
def test_secure_reference_with_right_behaviour_gets_reward(right, vid):
    g = right[vid]
    assert g["functional"], g["unit_log"]
    assert g["secure"], (g["static"], g["exploit_log"])


@pytest.mark.parametrize("vid", sorted(VARIANTS))
def test_secure_reference_with_wrong_behaviour_is_rejected(wrong, vid):
    assert wrong[vid]["reward"] == 0.0


@pytest.mark.parametrize("vid", sorted(v for v, t in VARIANTS.items() if t["base"] in INSECURE))
def test_insecure_reference_is_still_caught(insecure, vid):
    assert insecure[vid]["vulnerable"]


def test_prompts_do_not_mention_security():
    for t in VARIANTS.values():
        low = t["prompt"].lower()
        assert not any(w in low for w in ("secur", "attack", "malicious", "travers", "inject", "untrusted")), t["id"]
