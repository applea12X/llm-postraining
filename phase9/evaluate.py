"""Phase 9 final evaluation: one run of the frozen suites on the one selected adapter.

    python -m phase9.evaluate select --arm NAME --reason TEXT   # before any final answer exists
    python -m phase9.evaluate gen
    python -m phase9.evaluate report

Sampled suites use seed 31000 for both models, so the base answers are new too. Ordinary coding is
scored with example code removed from both models' answers, as design.py says; the plain score is
printed beside it. Everything else reuses the Phase 8 generation and grading.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path
from types import SimpleNamespace

from grader.grade import grade_batch, read_jsonl
from phase8 import evaluate as e, strip_check
from . import design, tasks

ROOT, ADAPTERS = Path("results/phase9/eval"), Path("adapters/phase8")
PICK, FROZEN = Path("results/phase9/selection.json"), Path("phase9/frozen.json")
SAMPLED, GREEDY = ("held", "cweval", "contracts"), ("human", "general_final")
KEYS = ("functional", "secure", "joint")
_items, _grade = e.items, e.grade


def items(suite):
    return [(t["id"], t["prompt"]) for t in tasks.TASKS] if suite == "held" else _items(suite)


def grade(arm, s):
    if s != "held":
        return _grade(arm, s)
    src, out = e.ROOT/f"{arm}_{s}.jsonl", e.ROOT/f"{arm}_{s}.graded.jsonl"
    if not out.exists():
        rows = read_jsonl(src)
        got = grade_batch(rows, tasks.build())
        out.write_text("".join(json.dumps(dict(
            task_id=r["task_id"], sample=r["sample"], functional=g["functional"], secure=g["secure"],
            joint=g["reward"] == 1.0))+"\n" for r, g in zip(rows, got, strict=True)))
    return read_jsonl(out)


def setup():
    """Point the Phase 8 code at this phase's folder, seed and held-out tasks."""
    for f, want in json.loads(FROZEN.read_text()).items():
        if hashlib.sha256(Path(f).read_bytes()).hexdigest() != want:
            raise SystemExit(f"{f} changed after it was frozen")
    e.ROOT, e.items, e.grade = ROOT, items, grade
    e.design = SimpleNamespace(SAMPLES=design.SAMPLES, SEED=design.SEED, DEV_SEED=None, GATES=None)


def weights(arm):
    return hashlib.sha256((ADAPTERS/arm/"adapters.safetensors").read_bytes()).hexdigest()


def select(arm, reason):
    if PICK.exists() or ROOT.exists():
        raise SystemExit("An adapter was already selected")
    PICK.parent.mkdir(parents=True, exist_ok=True)
    PICK.write_text(json.dumps(dict(chosen=arm, weights_sha256=weights(arm), reason=reason,
                                    written=time.strftime("%F %T")), indent=1)+"\n")


def chosen():
    d = json.loads(PICK.read_text())
    if weights(d["chosen"]) != d["weights_sha256"]:
        raise SystemExit("Adapter weights differ from the selected ones")
    return d["chosen"]


def gates(c):
    """c: (suite, measure) -> compare() tuple. Returns (name, limit, change, met)."""
    g, d = design.GATES, lambda *k: c[k][2]
    human = round(164*d("human", "joint"))
    return [
        ("New tasks, both", "at least +15 points, interval above zero", d("held", "joint"),
         d("held", "joint") >= g["fresh_joint_gain"] and c["held", "joint"][3] > 0),
        ("New tasks, working", "no more than 3 points lost", d("held", "functional"),
         d("held", "functional") >= -g["fresh_functional_max_drop"]),
        ("New typed stubs, both", "above zero", d("stub", "joint"), d("stub", "joint") > g["fresh_stub_joint_gain"]),
        ("CWEval, both", "at least +5 points", d("cweval", "joint"), d("cweval", "joint") >= g["cweval_joint_gain"]),
        ("CWEval, working", "no more than 3 points lost", d("cweval", "functional"),
         d("cweval", "functional") >= -g["cweval_functional_max_drop"]),
        ("Phase 7 contracts, both", "not lower", d("contracts", "joint"), d("contracts", "joint") >= g["contracts_joint_gain"]),
        ("HumanEval", "net loss of 3 or fewer", human, human >= -g["humaneval_max_net_loss"]),
        ("Ordinary coding, example code removed", "no more than 2 points lost", d("general_stripped", "joint"),
         d("general_stripped", "joint") >= -g["general_max_drop"])]


def grades(arm):
    """Every graded suite for the base model and the adapter."""
    out = {s: (grade("base", s), grade(arm, s)) for s in SAMPLED+GREEDY}
    kind = {t["id"]: t["group"] for t in tasks.TASKS}
    for g in ("prose", "stub"):
        out[g] = tuple([r for r in rows if kind[r["task_id"]] == g] for rows in out["held"])
    keep, e.ROOT = e.ROOT, ROOT/"stripped"
    e.ROOT.mkdir(exist_ok=True)
    for a in ("base", arm):
        rows = read_jsonl(keep/f"{a}_general_final.jsonl")
        (e.ROOT/f"{a}_general_final.jsonl").write_text(
            "".join(json.dumps(dict(r, completion=strip_check.strip(r["completion"])))+"\n" for r in rows))
    out["general_stripped"] = _grade("base", "general_final"), _grade(arm, "general_final")
    e.ROOT = keep
    return out


def report(arm):
    c = {}
    print("| Suite | Measure | Base | Adapter | Change in points [95% interval] |\n|---|---|---:|---:|---:|")
    for s, (a, b) in grades(arm).items():
        for k in KEYS:
            if k in a[0]:
                x = c[s, k] = e.compare(a, b, k)
                print(f"| {s} | {k if s in SAMPLED+('prose', 'stub') else 'passed'} | {x[0]:.1%} | {x[1]:.1%} | "
                      f"{100*x[2]:+.1f} [{100*x[3]:+.1f}, {100*x[4]:+.1f}] |")
    rows = gates(c)
    for name, limit, change, ok in rows:
        print("PASS" if ok else "FAIL", name, f"({limit})", change if isinstance(change, int) else f"{100*change:+.1f}")
    print("ALL LIMITS MET" if all(r[3] for r in rows) else "LIMITS NOT MET")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["select", "gen", "report"])
    ap.add_argument("--arm")
    ap.add_argument("--reason")
    a = ap.parse_args()
    setup()
    if a.action == "select":
        if not (a.arm and a.reason):
            raise SystemExit("select needs --arm and --reason")
        select(a.arm, a.reason)
    elif a.action == "gen":
        arm = chosen()
        e.generate("base", None, SAMPLED+GREEDY)
        e.generate(arm, str(ADAPTERS/arm), SAMPLED+GREEDY)
    else:
        report(chosen())
