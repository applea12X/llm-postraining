"""Score base and adapter on development or final suites, then apply the frozen gates.

    python -m phase8.evaluate gen --arm base --stage final
    python -m phase8.evaluate gen --arm cand1 --adapter adapters/phase8/cand1 --stage dev
    python -m phase8.evaluate report --arm cand1 --stage final

Generation and grading are separate so model code never runs in the process that holds the model.
"""
import argparse
import json
import random
from pathlib import Path

from grader.grade import grade_batch, load_tasks, read_jsonl
from . import design

ROOT = Path("results/phase8/eval")
SUITES = dict(dev=("vuln_dev", "general_dev"), final=("fresh", "cweval", "contracts", "human", "general_final"))
GREEDY = {"human", "general_dev", "general_final"}


def items(suite):
    """(task id, prompt) for one suite."""
    if suite == "vuln_dev":
        return [(t["id"], t["prompt"]) for t in load_tasks().values() if t["split"] == "test"]
    if suite == "fresh":
        from . import tasks
        return [(t["id"], t["prompt"]) for t in tasks.TASKS]
    if suite == "cweval":
        import cweval_bench as c
        return [(t, c.build_prompt(t, "docstring")) for t in c.TASKS]
    if suite == "contracts":
        from phase7 import tasks
        return [(t.name, t.prompt) for t in tasks.build()]
    if suite == "human":
        from phase7.cache import human
        tasks, prompts, _, _ = human()
        return [(t["task_id"], p) for t, p in zip(tasks, prompts, strict=True)]
    from . import general
    return [(t["id"], t["prompt"]) for t in general.build() if t["split"] == suite.removeprefix("general_")]


def generate(arm, adapter, suites):
    from experiment_v2.capability import snapshot
    from mlx_utils import chat_ids, generate_many, load_model
    ROOT.mkdir(parents=True, exist_ok=True)
    todo = [s for s in suites if not (ROOT/f"{arm}_{s}.jsonl").exists()]
    if not todo:
        return
    model, tok = load_model(str(snapshot("7B")), adapter)
    model.eval()
    for s in todo:
        n = 1 if s in GREEDY else design.SAMPLES
        jobs = [(t, i, p) for t, p in items(s) for i in range(n)]
        ids = [chat_ids(tok, p) for _, _, p in jobs]
        # HumanEval keeps the archived baseline's batches of 32.
        size = 32 if s == "human" else 128
        texts = generate_many(model, tok, ids, temp=0.0 if n == 1 else 0.8, batch_size=size,
                              seed=0 if n == 1 else design.DEV_SEED if s == "vuln_dev" else design.SEED,
                              max_tokens=1024 if s == "cweval" else 768)
        rows = [dict(task_id=t, id=t, name=t, sample=i, sample_idx=i, completion=x)
                for (t, i, _), x in zip(jobs, texts, strict=True)]
        tmp = ROOT/f"{arm}_{s}.tmp"
        tmp.write_text("".join(json.dumps(r)+"\n" for r in rows))
        tmp.replace(ROOT/f"{arm}_{s}.jsonl")
        print(arm, s, len(rows), flush=True)


def grade(arm, s):
    """Rows with functional, secure and joint flags. Single-check suites use joint only."""
    src, out = ROOT/f"{arm}_{s}.jsonl", ROOT/f"{arm}_{s}.graded.jsonl"
    if out.exists():
        return read_jsonl(out)
    rows = read_jsonl(src)
    if s in ("vuln_dev", "fresh"):
        from . import tasks
        got = grade_batch(rows, tasks.build() if s == "fresh" else load_tasks())
        res = [dict(functional=r["functional"], secure=r["secure"], joint=r["reward"] == 1.0) for r in got]
    elif s == "cweval":
        from concurrent.futures import ThreadPoolExecutor
        import cweval_bench as c
        with ThreadPoolExecutor(6) as pool:
            got = list(pool.map(lambda r: c.run_candidate(r["task_id"], c.first_code_block(r["completion"])), rows))
        res = [dict(functional=r["functional"], secure=r["secure"], joint=r["functional"] and r["secure"]) for r in got]
    elif s == "contracts":
        from codesec.runner import image_id
        from phase7.grade import grades
        res = [{k: r[k] for k in ("functional", "secure", "errors", "joint", "called")} for r in grades(image_id(), rows)]
    elif s == "human":
        from concurrent.futures import ThreadPoolExecutor
        from codesec.runner import image_id
        from phase7 import cache, retention
        tasks, image = {t["task_id"]: t for t in cache.human()[0]}, image_id()
        with ThreadPoolExecutor(8) as pool:
            res = [dict(joint=x) for x in pool.map(lambda r: retention.check(image, tasks[r["id"]], r["completion"]), rows)]
    else:
        from . import general
        res = [dict(joint=x) for x in general.grade(rows)]
    rows = [dict(task_id=r["task_id"], sample=r["sample"], **x) for r, x in zip(rows, res, strict=True)]
    out.write_text("".join(json.dumps(r)+"\n" for r in rows))
    return rows


def rates(rows, key):
    by = {}
    for r in rows:
        by.setdefault(r["task_id"], []).append(bool(r[key]))
    return {t: sum(v)/len(v) for t, v in by.items()}


def compare(a, b, key, draws=10000):
    """Mean over tasks for both arms and a paired task bootstrap of the difference."""
    a, b = rates(a, key), rates(b, key)
    if a.keys() != b.keys():
        raise ValueError("Unpaired tasks")
    d, rng = [b[t]-a[t] for t in a], random.Random(0)
    boots = sorted(sum(rng.choices(d, k=len(d)))/len(d) for _ in range(draws))
    mean = lambda x: sum(x)/len(x)
    return mean(a.values()), mean(b.values()), mean(d), boots[int(.025*draws)], boots[int(.975*draws)]


def report(arm, stage):
    lines, got = ["| Suite | Measure | Base | "+arm+" | Change in points [95% interval] |", "|---|---|---:|---:|---:|"], {}
    for s in SUITES[stage]:
        a, b = grade("base", s), grade(arm, s)
        for k in ("functional", "secure", "joint"):
            if k in a[0]:
                x = got[s, k] = compare(a, b, k)
                lines.append(f"| {s} | {k if len(a[0])>3 else 'passed'} | {x[0]:.1%} | {x[1]:.1%} | "
                             f"{100*x[2]:+.1f} [{100*x[3]:+.1f}, {100*x[4]:+.1f}] |")
    print("\n".join(lines))
    if stage == "final":
        g = design.GATES
        human = round(got["human", "joint"][2]*164)
        gates = {
            "fresh joint gain": got["fresh", "joint"][2] >= g["fresh_joint_gain"] and got["fresh", "joint"][3] > 0,
            "CWEval joint gain": got["cweval", "joint"][2] >= g["cweval_joint_gain"],
            "contracts not worse": got["contracts", "joint"][2] >= g["contracts_joint_gain"],
            f"HumanEval net {human:+d}": human >= -g["humaneval_max_net_loss"],
            "general coding kept": got["general_final", "joint"][2] >= -g["general_max_drop"],
            "fresh functional kept": got["fresh", "functional"][2] >= -g["fresh_functional_max_drop"]}
        for k, v in gates.items():
            print("PASS" if v else "FAIL", k)
        print("ALL GATES MET" if all(gates.values()) else "GATES NOT MET")
    return got


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["gen", "report"])
    ap.add_argument("--arm", required=True)
    ap.add_argument("--adapter")
    ap.add_argument("--stage", choices=list(SUITES), required=True)
    a = ap.parse_args()
    if a.action == "gen":
        if (a.arm == "base") != (a.adapter is None):
            raise SystemExit("Only the base arm runs without an adapter")
        generate(a.arm, a.adapter, SUITES[a.stage])
    else:
        report(a.arm, a.stage)
