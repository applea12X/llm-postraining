"""Export per-task counts from private grades, or verify the published Phase 9 tables offline.

    python -m phase9.report --export   # needs results/phase9 and results/phase8
    python -m phase9.report            # checks PHASE9.md against phase9/counts.json
"""
import argparse
import json
from pathlib import Path

from phase8 import evaluate as e, report as p8
from . import evaluate as v

DOC, COUNTS, MARK = Path("PHASE9.md"), Path("phase9/counts.json"), "<!-- phase9 -->"
ARM, STRONGER, FAILED, PHASE8 = "a7_avg_s8", "a7_avg_s10", "a5_avg_s8", "a4_avg_s8"
TASKS = dict(held=34, cweval=24, contracts=32, vuln_dev=36)
# CWEval tasks whose pattern Phase 9 training tasks were written for after Phase 8 missed them.
TARGETED = ("022_2", "095_0", "643_0")
KEYS = p8.KEYS
NAME = dict(held="New security tasks", prose="New tasks, plain requests", stub="New tasks, typed stubs",
            cweval="CWEval (outside benchmark)", contracts="Phase 7 contracts", human="HumanEval, passed",
            general_final="Ordinary coding, passed", general_stripped="Ordinary coding, example code removed")
WORD = dict(functional="working", secure="secure", joint="**both**")


def export():
    dev, root = Path("results/phase8/eval"), v.ROOT
    pick = json.loads(v.PICK.read_text())
    assert pick["chosen"] == ARM
    return dict(
        arm=ARM, weights_sha256=pick["weights_sha256"], kind={t["id"]: t["group"] for t in v.tasks.TASKS},
        final={s: {a: p8.sampled(root, a, s) for a in ("base", ARM)} for s in v.SAMPLED},
        paired=dict(human=p8.paired(root, ARM, "human"), general_final=p8.paired(root, ARM, "general_final"),
                    general_stripped=p8.paired(root/"stripped", ARM, "general_final")),
        development={a: p8.sampled(dev, a, "vuln_dev") for a in ("base", PHASE8, FAILED, STRONGER, ARM)},
        development_general={a: p8.paired(dev, a, "general_dev") for a in (PHASE8, FAILED, STRONGER, ARM)})


def validate(d):
    n = v.design.SAMPLES
    for s, x in [*d["final"].items(), ("vuln_dev", d["development"])]:
        for c in x.values():
            if len(c) != TASKS[s] or c.keys() != x["base"].keys():
                raise ValueError(f"Wrong tasks in {s}")
            for f, k, j in c.values():
                if not (0 if s == "contracts" else max(0, f+k-n)) <= j <= min(f, k) or max(f, k) > n:
                    raise ValueError(f"Inconsistent grades in {s}")
    if any(sum(x.values()) != (164 if s == "human" else 198) for s, x in d["paired"].items()):
        raise ValueError("Wrong paired total")
    if any(sum(x.values()) != 100 for x in d["development_general"].values()):
        raise ValueError("Wrong development total")


def tables(d):
    head = ["| Suite and measure | Base | Adapter | Change in points [95% interval] |", "|---|---:|---:|---:|"]
    got, final = {}, dict(d["final"])
    for g in ("prose", "stub"):
        final[g] = {a: {t: c for t, c in x.items() if d["kind"][t] == g} for a, x in final["held"].items()}

    def rows(x, name, suite=None, keys=KEYS):
        out = []
        for k in keys:
            i = KEYS.index(k)
            t, r = p8.line(f"{name}, {WORD[k]}", p8.flat(x["base"], i), p8.flat(x[ARM], i))
            got[suite, k] = r
            out.append(t)
        return out

    out = ["**Final suites**", "", *head]
    for s in v.SAMPLED:
        out += rows(final[s], NAME[s], s)
    for s, p in d["paired"].items():
        t, got[s, "joint"] = p8.line(NAME[s], *p8.unpair(p))
        out.append(t)
    split = [t for g in ("prose", "stub") for t in rows(final[g], NAME[g], g)]
    pts = lambda x: f"{x:+d}" if isinstance(x, int) else f"{100*x:+.1f} points"
    out += ["", "**Limits set before training**", "", "| Measure | Limit | Result | Met |", "|---|---|---:|---|"]
    out += [f"| {a} | {b} | {pts(c)} | {'yes' if ok else '**no**'} |" for a, b, c, ok in v.gates(got)]
    out += ["", "**New security tasks by request format**", "", *head, *split]
    rest = {a: {t: c for t, c in x.items() if t not in TARGETED} for a, x in final["cweval"].items()}
    if len(rest["base"]) != TASKS["cweval"]-len(TARGETED):
        raise ValueError("Targeted CWEval tasks not found")
    out += ["", "**CWEval without the three tasks whose pattern was targeted**", "", *head, *rows(rest, "21 CWEval tasks")]
    out += ["", "**Development scores**", "", "| Adapter | Working | Secure | Both | Ordinary coding |",
            "|---|---:|---:|---:|---:|"]
    total = TASKS["vuln_dev"]*v.design.SAMPLES
    for a, x in d["development"].items():
        p = d["development_general"][ARM if a == "base" else a]
        k = p["both"]+p["base_only" if a == "base" else "adapter_only"]
        out.append(f"| {a} | "+" | ".join(f"{sum(c[i] for c in x.values())/total:.1%}" for i in range(3))+f" | {k}/100 |")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", action="store_true")
    write = ap.parse_args().export
    if write:
        COUNTS.write_text(json.dumps(export(), separators=(",", ":"))+"\n")
    d = json.loads(COUNTS.read_text())
    validate(d)
    text = DOC.read_text().split(MARK)
    if len(text) != 3:
        raise SystemExit("PHASE9.md needs two table markers")
    new = MARK.join([text[0], "\n"+tables(d)+"\n", text[2]])
    if DOC.read_text() != new:
        if not write:
            raise SystemExit("PHASE9.md tables are stale")
        DOC.write_text(new)
    print("Phase 9 tables match the counts")
