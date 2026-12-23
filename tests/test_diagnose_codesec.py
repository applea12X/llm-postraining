"""Only synthetic snippets run in this test process."""
import json

import diagnose_codesec as diag
from codesec import worker


def test_http_probe_detects_calls_even_if_candidate_later_raises():
    def check(body):
        return worker.check(dict(code="def handle():\n    " + body, entry="handle",
                                 test=diag.REQUEST_CHECK))

    assert check("raise ValueError()") == "pass"
    assert check("requests.get('dummy')\n    raise ValueError()") == "assertion"


def test_exception_sensitivity_keeps_missing_rejection_a_failure():
    test = """def check(candidate):
    def assert_raises(f, x, exc_types=(IndexError,)):
        try:
            f(x)
        except exc_types:
            return
        except Exception:
            assert False
        assert False
    assert_raises(candidate, -1)
"""
    task = {"source": "SecEvalPlus", "Test-SP": test}
    probe = diag.probes(task)["any_exception"]
    assert task["Test-SP"] == test
    assert not diag.probes(dict(task, source="SecEvalBase"))

    def run(body, suite):
        return worker.check(dict(code=f"def read(x): {body}", entry="read", test=suite))

    assert run("raise ValueError()", test) == "assertion"
    assert run("raise ValueError()", probe) == "pass"
    assert run("return None", probe) == "assertion"


def test_replay_retains_original_and_only_regrades_changes(monkeypatch):
    test = "def check(candidate): assert candidate(1) == 1"
    task = {"ID": "a", "source": "SecEvalBase", "Entry_Point": "read",
            "Secure Code": "def read(x): return x", "Insecure Code": "def read(x): return 0",
            "Test": test, "Test-FP": test, "Test-SP": test}
    calls = []

    def synthetic(image, code, t, name):
        calls.append(name)
        return worker.check(dict(code=code, entry=t["Entry_Point"], test=t[name]))

    monkeypatch.setattr(diag.runner, "run", synthetic)
    rows = {"base": [{"id": "a", "reply": task["Secure Code"] + "\nprint(read())",
                      "result": ["invalid", "invalid"]}],
            "r5": [{"id": "a", "reply": task["Secure Code"], "result": ["pass", "pass"]}]}
    result = diag.replay("fixture", {"a": task}, rows)
    assert result["controls"]["a"] == ["pass", "assertion"]
    assert diag.totals(result["samples"], "original") == dict(invalid=1, functional=1, joint=1)
    assert diag.totals(result["samples"], "cleaned") == dict(invalid=0, functional=2, joint=2)
    assert calls.count("Test-FP") == calls.count("Test") == 1


def test_training_audit_counts_repeated_prompts(tmp_path):
    for name in ("sft", "dpo"):
        (tmp_path / name).mkdir()
    sql = 'def lookup(c, x): return c.execute("SELECT ?", (x,))'
    (tmp_path / "sft/train.jsonl").write_text(json.dumps({"messages": [{"content": sql}]}))
    pair = {"prompt": "lookup", "chosen": sql, "rejected": "return None"}
    (tmp_path / "dpo/train.jsonl").write_text(json.dumps(pair))
    (tmp_path / "dpo/valid.jsonl").write_text(json.dumps(dict(pair, rejected="return 0")))
    audit = diag.training_audit(tmp_path)
    assert audit["sql_with_args"] == audit["sql_pairs"] == audit["valid_prompt_seen"] == 1
    assert audit["sql_explicit_raise"] == audit["type_or_index_raise"] == 0
