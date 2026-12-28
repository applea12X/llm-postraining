"""Export counts from private grades, or verify the published Phase 10 tables offline.

    python -m phase10.report --export   # needs results/phase10
    python -m phase10.report            # checks PHASE10.md against phase10/counts.json

The averaged change takes the mean of the three runs for each task (or SeCodePLT scenario), then resamples
tasks or scenarios. Its interval covers the choice of tasks. Three runs are too few to put an interval on
the choice of training seed, so each run is also shown.
"""
import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

DOC, COUNTS, MARK = Path("PHASE10.md"), Path("phase10/counts.json"), "<!-- phase10 -->"
RUNS, PROMPTED, WIDE = ("a7_avg_s8", "a8_avg_s8", "a9_avg_s8"), "base_prompted", "b1_avg_s8"
SUITES = dict(held=("New security tasks", 34), cweval=("CWEval", 24), contracts=("Phase 7 contracts", 32),
              human=("HumanEval", 164), general_stripped=("Ordinary coding, example code removed", 198))
WORD = ("working", "secure", "**both**")
OUTSIDE = ("base", PROMPTED, *RUNS, WIDE, "base_policy", "a7_avg_s8_policy")
UNFAMILIAR = ("179", "200", "352", "770", "915")


def tally(rows, name):
    """task -> [working, secure, both, answers]"""
    out = {}
    for r in rows:
        c = out.setdefault(r[name], [0, 0, 0, 0])
        both = r["joint"] if "joint" in r else r["functional"] and r["secure"]
        for i, x in enumerate((r.get("functional", both), r.get("secure", both), both, True)):
            c[i] += bool(x)
    return out


def export():
    from phase9 import evaluate as v
    from . import outside as o, replicate
    replicate.setup()
    d = dict(suites={s: {} for s in SUITES}, outside={})
    for arm in (*RUNS, PROMPTED, WIDE):
        g = v.grades(arm)
        for s in SUITES:
            d["suites"][s]["base"], d["suites"][s][arm] = (tally(x, "task_id") for x in g[s])
    for arm in OUTSIDE:
        d["outside"][arm] = tally(o.grade(arm), "id")
    d["scenario"] = o.scenarios(o.eligible())
    assert set(UNFAMILIAR) == o.UNFAMILIAR
    return d


def validate(d):
    for s, arms in [*d["suites"].items(), ("outside", d["outside"])]:
        for a, c in arms.items():
            if len(c) != (866 if s == "outside" else SUITES[s][1]) or c.keys() != arms["base"].keys():
                raise ValueError(f"Wrong tasks in {s} {a}")
            n = 2 if s == "outside" else 1 if s in ("human", "general_stripped") else 8
            if any(x[3] != n or max(x[:3]) > n or x[2] > min(x[:2]) for x in c.values()):
                raise ValueError(f"Inconsistent grades in {s} {a}")
    if d["scenario"].keys() != d["outside"]["base"].keys() or len(set(d["scenario"].values())) != 168:
        raise ValueError("Wrong scenarios")


def compare(base, runs, i, group=lambda t: t, draws=10000):
    """Base mean, mean of each run, averaged change and its 95% interval. Groups weigh equally, then tasks within them."""
    avg = lambda x: sum(x)/len(x)

    def unit(c):
        by = defaultdict(list)
        for t, x in c.items():
            by[group(t)].append(x[i]/x[3])
        return {g: avg(v) for g, v in by.items()}
    b, rs = unit(base), [unit(r) for r in runs]
    if any(r.keys() != b.keys() for r in rs):
        raise ValueError("Unpaired groups")
    d, rng = [avg([r[g] for r in rs])-b[g] for g in sorted(b)], random.Random(0)
    boot = sorted(avg(rng.choices(d, k=len(d))) for _ in range(draws))
    return avg(b.values()), [avg(r.values()) for r in rs], avg(d), boot[int(.025*draws)], boot[int(.975*draws)]


change = lambda x: f"{100*x[2]:+.1f} [{100*x[3]:+.1f}, {100*x[4]:+.1f}]"


def results(d):
    """Averaged result of the three runs. (suite, measure index) -> compare() tuple"""
    out, scene = {}, d["scenario"].get
    for s, arms in d["suites"].items():
        for i in ((2,) if s in ("human", "general_stripped") else (0, 1, 2)):
            out[s, i] = compare(arms["base"], [arms[a] for a in RUNS], i)
    keep = lambda c: {t: x for t, x in c.items() if t not in ("022_2", "095_0", "643_0")}
    kind = lambda c, new: {t: x for t, x in c.items() if (t.split("_")[1] in UNFAMILIAR) == new}
    cw, out_ = d["suites"]["cweval"], d["outside"]
    for i in range(3):
        out["cweval_rest", i] = compare(keep(cw["base"]), [keep(cw[a]) for a in RUNS], i)
        out["outside", i] = compare(out_["base"], [out_[a] for a in RUNS], i, scene)
        for new in (False, True):
            out[f"outside_{'untrained' if new else 'trained'}", i] = compare(
                kind(out_["base"], new), [kind(out_[a], new) for a in RUNS], i, scene)
    return out


NAME = {**{s: n for s, (n, _) in SUITES.items()}, "cweval_rest": "CWEval without 3 targeted tasks",
        "outside": "SeCodePLT", "outside_trained": "SeCodePLT, weakness types with training tasks",
        "outside_untrained": "SeCodePLT, other weakness types"}


def tables(d):
    r = results(d)

    def block(names):
        out = ["| Suite and measure | Base | Run 1 (published) | Run 2 | Run 3 | Average change [95% interval] |", "|---|---:|---:|---:|---:|---:|"]
        for (s, i), x in r.items():
            if s in names:
                label = "passed" if s in ("human", "general_stripped") else WORD[i]
                out.append(f"| {NAME[s]}, {label} | {x[0]:.1%} | "+" | ".join(f"{y:.1%}" for y in x[1])+f" | {change(x)} |")
        return out

    def one(name, base, arm, i, group=lambda t: t):
        x = compare(base, [arm], i, group)
        return f"| {name} | {x[0]:.1%} | {x[1][0]:.1%} | {change(x)} |"
    head = lambda a, b: [f"| Suite and measure | {a} | {b} | Change in points [95% interval] |", "|---|---:|---:|---:|"]
    o, scene = d["outside"], d["scenario"].get
    out = ["**Three training runs**", "", *block([*SUITES, "cweval_rest"])]
    out += ["", "**SeCodePLT, three training runs**", "", *block(["outside", "outside_trained", "outside_untrained"])]
    out += ["", "**SeCodePLT, the one planned comparison**", "", *head("Base", "Published adapter")]
    out += [one(f"866 tasks, {WORD[i]}", o["base"], o[RUNS[0]], i, scene) for i in range(3)]
    out += ["", "**Base model told to write secure code**", "", *head("Base", "Base with security prompt")]
    for s in d["suites"]:
        a = d["suites"][s]
        out += [one(f"{NAME[s]}, {WORD[i] if s not in ('human', 'general_stripped') else 'passed'}", a["base"], a[PROMPTED], i)
                for i in ((2,) if s in ("human", "general_stripped") else (0, 2))]
    out += [one(f"SeCodePLT, {WORD[i]}", o["base"], o[PROMPTED], i, scene) for i in (0, 2)]
    out += ["", "**SeCodePLT with each task's security policy in the request**", "", *head("Base", "Published adapter")]
    out += [one(f"866 tasks, {WORD[i]}", o["base_policy"], o["a7_avg_s8_policy"], i, scene) for i in range(3)]
    out += ["", "**Wider training data, not adopted**", "", *head("Published adapter", "Wider data")]
    out += [one(f"SeCodePLT, {WORD[i]}", o[RUNS[0]], o[WIDE], i, scene) for i in range(3)]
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
        raise SystemExit("PHASE10.md needs two table markers")
    new = MARK.join([text[0], "\n"+tables(d)+"\n", text[2]])
    if DOC.read_text() != new:
        if not write:
            raise SystemExit("PHASE10.md tables are stale")
        DOC.write_text(new)
    print("Phase 10 tables match the counts")
