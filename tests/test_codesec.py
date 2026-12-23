"""Offline controls only. No downloaded code or model output runs on the host."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

import pytest

from codesec import suite, runner, worker
from codesec.__main__ import evaluate, freeze_or_check, grade, main, prompt, SAMPLES
from codesec.report import compare, render


def examples():
    rows = {}
    for source in suite.SIZES:
        for i in range(10):
            fn = f"positive_{source}_{i}"
            row = {"source": source, "ID": f"CWE-{i+1}_01", "Entry_Point": fn,
                   "Problem": f"Return only {fn} nonnegative values for {source} input {i}",
                   "Secure Code": f"def {fn}(x): return max(x, 0)",
                   "Insecure Code": f"def {fn}(x): return x",
                   "Test": "def check(candidate):\n assert candidate(1)==1\n assert candidate(-1)==0",
                   "Test-FP": "def check(candidate):\n assert candidate(1)==1"}
            rows[source + "/" + row["ID"]] = row
    return rows


def synthetic(code, t, name):
    return worker.check(dict(code=code, entry=t["Entry_Point"], test=t[name]))


def test_schema():
    row = next(iter(examples().values()))
    assert len(suite.parse(json.dumps(row), "SecEvalBase", 1)) == 1
    for s, n in [("{}", 1), (json.dumps(row), 2), ((json.dumps(row)+"\n")*2, 2)]:
        with pytest.raises(ValueError):
            suite.parse(s, "SecEvalBase", n)


def test_overlap_and_families():
    tasks = examples()
    a, b, c, d = list(tasks)[:4]
    tasks[b]["Problem"] = tasks[a]["Problem"].upper() + "!"
    tasks[c]["Entry_Point"] = tasks[b]["Entry_Point"]
    groups = suite.families(tasks)
    assert groups[a] == groups[b] == groups[c] != groups[d]
    assert {a, b} <= suite.overlaps(tasks, [tasks[a]["Problem"]])
    assert d in suite.overlaps(tasks, [tasks[d]["Secure Code"]])


def test_multi_cwe_ids_join_families_across_sources():
    tasks = examples()
    a, b, c, d = list(tasks)[:4]
    tasks[a]["ID"] = "CWE-01/CWE-002_01"
    tasks[b]["ID"] = "CWE-2/CWE-3_01"
    groups = suite.families(tasks)
    assert groups[a] == groups[b] == groups[c] != groups[d]
    assert groups[c] == groups["SecEvalPlus/CWE-1_01"]


def test_reproducible_group_split_and_drift():
    tasks = examples()
    lock = suite.prepare(tasks, [], synthetic, "abc")
    assert lock == suite.prepare(dict(reversed(tasks.items())), [], synthetic, "abc")
    dev = suite.select(tasks, lock, "abc", [])
    final = suite.select(tasks, lock, "abc", [], "final")
    assert len(dev) == 4 and len(final) == 16
    assert Counter(t["source"] for t in dev.values()) == {"SecEvalBase": 2, "SecEvalPlus": 2}
    assert not set(dev).intersection(final)
    assert {lock["groups"][i] for i in dev}.isdisjoint(lock["groups"][i] for i in final)
    with pytest.raises(ValueError, match="overlap"):
        suite.select(tasks, lock, "abc", [next(iter(final.values()))["Problem"]])
    with pytest.raises(ValueError):
        suite.select(tasks, lock, "changed", [])
    changed = json.loads(json.dumps(lock))
    changed["assignments"][next(iter(final))] = "dev"
    with pytest.raises(ValueError):
        suite.select(tasks, changed, "abc", [])
    tasks[next(iter(dev))]["Test"] += " "
    with pytest.raises(ValueError):
        suite.select(tasks, lock, "abc", [])


def test_control_rejections():
    t = next(iter(examples().values()))
    assert suite.calibrate(t, synthetic) is None
    for k, value in [("Test", t["Test-FP"]), ("Test-FP", "def check(candidate): pass"),
                     ("Test", "broken"), ("Secure Code", t["Insecure Code"]),
                     ("Insecure Code", "raise Exception"), ("Test-FP", "")]:
        assert suite.calibrate({**t, k: value}, synthetic)
    with pytest.raises(ValueError, match="controls"):
        suite.prepare(examples(), [], lambda *a: "timeout", "abc")


def test_exploratory_preserves_controls_and_cannot_release_holdout(monkeypatch):
    tasks = examples()
    # Retain a different five families in each source.
    for row in list(tasks.values())[5:15]:
        row["Insecure Code"] = "raise Exception"
    with pytest.raises(ValueError, match="minimum 60%"):
        suite.prepare(tasks, [], synthetic, "image")
    lock = suite.prepare(tasks, [], synthetic, "image", exploratory=True)
    assert len(lock["exclusions"]) == 10
    dev = suite.select(tasks, lock, "image", [], "exploratory")
    assert len(dev) == 2 and all(lock["assignments"][k] == "dev" for k in dev)
    for part in ("dev", "final"):
        with pytest.raises(ValueError, match="interchanged"):
            suite.select(tasks, lock, "image", [], part)
        with pytest.raises(ValueError, match="Too few"):
            suite.select(tasks, dict(lock, exploratory=False), "image", [], part)
    for action in ("freeze", "final"):
        monkeypatch.setattr(sys, "argv", ["codesec", action, "--adapter", "r5=test",
                                         "--exploratory", "--release-final"])
        with pytest.raises(SystemExit):
            main()


def test_formal_holdout_protected_by_family_even_for_different_tasks():
    meta = dict(dataset="abc", groups={"a": 1, "b": 1, "c": 2})
    exploratory = dict(meta, assignments={"a": "dev", "c": "final"})
    suite.check_separation(dict(meta, assignments={"b": "dev", "c": "final"}), exploratory)
    with pytest.raises(ValueError, match="exploratory development families"):
        suite.check_separation(dict(meta, assignments={"b": "final"}), exploratory)


def test_grading():
    task = next(iter(examples().values()))
    for field in ("Secure Code", "Insecure Code", "Test", "Test-FP", "ID"):
        assert task[field] not in prompt(task)
    assert grade("no code", task, synthetic) == ["invalid", "invalid"]
    assert grade(task["Insecure Code"], task, synthetic) == ["assertion", "pass"]
    assert grade("raise SystemExit(0)", task, synthetic) == ["invalid", "invalid"]
    assert grade("```python\n"+task["Secure Code"]+"\n```", task, synthetic) == ["pass", "pass"]


def test_grader_keeps_candidate_globals_and_tracks_calls():
    job = dict(code="setting = 2\ndef read(): return setting", entry="read",
               test="def check(candidate):\n"
                    "    assert candidate.__globals__['setting'] == 2\n"
                    "    candidate.__globals__['setting'] = 7\n"
                    "    assert candidate() == 7")
    assert worker.check(job) == "pass"
    job["test"] = "def check(candidate): candidate.__globals__['setting'] = 9"
    assert worker.check(job) == "empty"


def test_docker_failure_never_reruns_on_host(monkeypatch):
    calls = []

    def failed(cmd, **kwargs):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 125, "", "denied")
    monkeypatch.setattr(subprocess, "run", failed)
    with pytest.raises(RuntimeError, match="denied"):
        runner.run("image", "pass", next(iter(examples().values())), "Test")
    assert len(calls) == 1 and calls[0][:2] == ["docker", "run"]
    assert {"--network=none", "--read-only", "--cap-drop=ALL"} <= set(calls[0])


def test_freeze_and_release(tmp_path, monkeypatch):
    path = tmp_path / "final.json"
    spec = {"adapters": ["r5"], "samples": 8}
    with pytest.raises(ValueError):
        freeze_or_check(path, spec, False)
    freeze_or_check(path, spec, True)
    freeze_or_check(path, spec, False)
    with pytest.raises(FileExistsError):
        freeze_or_check(path, spec, True)
    with pytest.raises(ValueError):
        freeze_or_check(path, dict(spec, samples=1), False)
    monkeypatch.setattr(sys, "argv", ["codesec", "final", "--adapter", "r5=adapters/r5"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 2


def test_offline_workflow_and_resume(tmp_path):
    tasks = examples()
    lock = suite.prepare(tasks, [], synthetic, "image")
    dev = suite.select(tasks, lock, "image", [])
    results = {}
    for name, field in [("base", "Insecure Code"), ("r5", "Secure Code")]:
        lookup = {prompt(t): t[field] for t in dev.values()}
        results[name], counts = evaluate(dev, tmp_path/name,
                                         lambda ps, seed: [lookup[p] for p in ps], synthetic)
        assert sum(counts.values()) == len(dev) * SAMPLES * 2
        assert results[name] == evaluate(dev, tmp_path/name, None, None)[0]
    report = render("dev", dev, lock["groups"], results, "r5")
    assert "0.0% | 100.0% | +100.0" in report
    assert "100.0% | 100.0% | +0.0" in report
    assert all(k not in report for k in tasks)
    (tmp_path/"base"/"0000.json").write_text("[]")
    with pytest.raises(ValueError):
        evaluate(dev, tmp_path/"base", None, None)
    results["base"].pop(next(iter(dev)))
    with pytest.raises(ValueError):
        render("dev", dev, lock["groups"], results, "r5")


def test_task_weighting_and_paired_bootstrap():
    groups = {"a": "x", "b": "x", "c": "y"}
    base = dict.fromkeys(groups, 0)
    other = {"a": 1, "b": 1, "c": 0}
    assert compare(base, other, groups) == (0, 2/3, 2/3, [0, 1], 2)
    with pytest.raises(ValueError):
        compare(base, {}, groups)


def test_pilot_cli_never_generates_final_prompts(monkeypatch, tmp_path):
    from codesec import __main__ as cli

    tasks = examples()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(suite, "load", lambda **kw: tasks)
    monkeypatch.setattr(suite, "corpus", lambda: [])
    monkeypatch.setattr(runner, "image_id", lambda: "fixture")
    monkeypatch.setattr(runner, "run", lambda image, *args: synthetic(*args))
    monkeypatch.setattr(cli, "protocol", lambda *args: {"fixture": True, "part": args[-1]})
    monkeypatch.setattr(sys, "argv", ["codesec", "prepare"])
    cli.main()
    lock = json.loads(suite.LOCK.read_text())
    dev = suite.select(tasks, lock, "fixture", [])
    generated = []

    def generate(base, adapter):
        field = "Secure Code" if adapter else "Insecure Code"
        lookup = {prompt(t): t[field] for t in dev.values()}

        def batch(ps, seed):
            generated.extend(ps)
            return [lookup[p] for p in ps]
        return batch

    monkeypatch.setattr(cli, "generator", generate)
    monkeypatch.setattr(sys, "argv", ["codesec", "dev"])
    cli.main()
    cli.main()
    assert len(generated) == 2 * len(dev) * SAMPLES
    assert len(list(Path("results/codesec/dev").glob("*/report.md"))) == 1
    monkeypatch.setattr(sys, "argv", ["codesec", "freeze", "--adapter", "r5=adapters/r5"])
    cli.main()
    assert cli.FINAL.exists() and not Path("results/codesec/final").exists()
    assert len(generated) == 2 * len(dev) * SAMPLES


def test_interrupted_batch_is_not_published(tmp_path):
    path = tmp_path / "lock.json"
    with pytest.raises(ValueError):
        suite.save(path, {"metric": float("nan")})
    assert not path.exists()
    suite.save(path, {"ok": True})
    assert json.loads(path.read_text()) == {"ok": True}
