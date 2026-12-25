"""Export per-task counts from private grades, or verify the published Phase 8 tables offline.

    python -m phase8.report --export   # needs results/phase8
    python -m phase8.report            # checks PHASE8.md against phase8/counts.json
"""
import argparse
import json
from pathlib import Path

from . import design, evaluate as e

DOC, COUNTS, MARK = Path("PHASE8.md"), Path("phase8/counts.json"), "<!-- phase8 -->"
ARM = "a4_avg_s8"
SAMPLED = dict(vuln_dev=36, fresh=39, cweval=24, contracts=32)          # suite: tasks, eight answers each
GREEDY = dict(general_dev=100, human=164, general_final=198)            # one answer each
KEYS = ("functional", "secure", "joint")
CANDIDATES = ("a1_500", "a1_1000", "a3_500", "a3_1000", "a4_800", "a4_1600", "a4_avg", ARM)
LABEL = dict(vuln_dev="Development security tasks", fresh="New security tasks", cweval="CWEval (outside benchmark)",
             contracts="Phase 7 contracts", general_dev="Development ordinary coding", human="HumanEval",
             general_final="Ordinary coding")


def sampled(root, arm, suite):
    by = {}
    for r in e.read_jsonl(root/f"{arm}_{suite}.graded.jsonl"):
        c = by.setdefault(r["task_id"], [0, 0, 0])
        for i, k in enumerate(KEYS):
            c[i] += bool(r[k])
    return by


def paired(root, arm, suite):
    a, b = ({r["task_id"]: bool(r["joint"]) for r in e.read_jsonl(root/f"{x}_{suite}.graded.jsonl")} for x in ("base", arm))
    assert a.keys() == b.keys()
    out = {k: 0 for k in ("both", "base_only", "adapter_only", "neither")}
    for t in a:
        out["both" if a[t] and b[t] else "base_only" if a[t] else "adapter_only" if b[t] else "neither"] += 1
    return out


def export():
    strip = Path("results/phase8/stripped")
    return dict(
        arm=ARM, weights_sha256=json.loads(Path("results/phase8/selection.json").read_text())["weights_sha256"],
        development={a: sampled(e.ROOT, a, "vuln_dev") for a in ("base",)+CANDIDATES},
        development_general={a: paired(e.ROOT, a, "general_dev") for a in CANDIDATES},
        final={s: {a: sampled(e.ROOT, a, s) for a in ("base", ARM)} for s in ("fresh", "cweval", "contracts")},
        final_general={s: paired(e.ROOT, ARM, s) for s in ("human", "general_final")},
        stripped={s: {a: sampled(strip, a, s) for a in ("base", ARM)} for s in ("fresh", "cweval")},
        stripped_general={s: paired(strip, ARM, s) for s in ("human", "general_final")})


def validate(d):
    def rows(x, suite):
        n = SAMPLED[suite]
        for v in x.values():
            if len(v) != n or v.keys() != x["base"].keys():
                raise ValueError(f"Wrong tasks in {suite}")
            for f, s, j in v.values():
                # Contracts also require the right error behavior, so only the upper bound holds there.
                if not (0 if suite == "contracts" else max(0, f+s-design.SAMPLES)) <= j <= min(f, s) or max(f, s) > design.SAMPLES:
                    raise ValueError(f"Inconsistent grades in {suite}")
    rows(d["development"], "vuln_dev")
    for part in ("final", "stripped"):
        for s, x in d[part].items():
            rows(x, s)
        for s, x in d[part+"_general"].items():
            if sum(x.values()) != GREEDY[s]:
                raise ValueError(f"Wrong total in {s}")
    if any(sum(x.values()) != GREEDY["general_dev"] for x in d["development_general"].values()):
        raise ValueError("Wrong development total")


def flat(counts, i):
    return [dict(task_id=t, x=k < c[i]) for t, c in counts.items() for k in range(design.SAMPLES)]


def unpair(p):
    a = [1]*p["both"]+[1]*p["base_only"]+[0]*p["adapter_only"]+[0]*p["neither"]
    b = [1]*p["both"]+[0]*p["base_only"]+[1]*p["adapter_only"]+[0]*p["neither"]
    return [[dict(task_id=i, x=v) for i, v in enumerate(z)] for z in (a, b)]


def line(name, a, b):
    x = e.compare(a, b, "x")
    return f"| {name} | {x[0]:.1%} | {x[1]:.1%} | {100*x[2]:+.1f} [{100*x[3]:+.1f}, {100*x[4]:+.1f}] |", x


def tables(d):
    head = ["| Suite and measure | Base | Adapter | Change in points [95% interval] |", "|---|---:|---:|---:|"]
    out, got = ["**Final suites**", "", *head], {}
    for s, x in d["final"].items():
        for i, k in enumerate(KEYS):
            t, got[s, k] = line(f"{LABEL[s]}, {dict(functional='working', secure='secure', joint='**both**')[k]}",
                                flat(x["base"], i), flat(x[ARM], i))
            out.append(t)
    for s, p in d["final_general"].items():
        t, got[s, "joint"] = line(LABEL[s]+", passed", *unpair(p))
        out.append(t)
    g = design.GATES
    human = round(164*got["human", "joint"][2])
    f = got["fresh", "joint"]
    pts = lambda v: f"{100*v:+.1f} points"
    gates = [
        ("New tasks, both", "at least +15 points, interval above zero", pts(f[2]), f[2] >= g["fresh_joint_gain"] and f[3] > 0),
        ("New tasks, working", "no more than 3 points lost", pts(got["fresh", "functional"][2]),
         got["fresh", "functional"][2] >= -g["fresh_functional_max_drop"]),
        ("CWEval, both", "at least +5 points", pts(got["cweval", "joint"][2]), got["cweval", "joint"][2] >= g["cweval_joint_gain"]),
        ("Phase 7 contracts, both", "not lower", pts(got["contracts", "joint"][2]),
         got["contracts", "joint"][2] >= g["contracts_joint_gain"]),
        ("HumanEval", "net loss of 3 or fewer", f"{human:+d}", human >= -g["humaneval_max_net_loss"]),
        ("Ordinary coding", "no more than 2 points lost", pts(got["general_final", "joint"][2]),
         got["general_final", "joint"][2] >= -g["general_max_drop"])]
    out += ["", "**Limits set before training**", "", "| Measure | Limit | Result | Met |", "|---|---|---:|---|"]
    out += [f"| {a} | {b} | {c} | {'yes' if ok else '**no**'} |" for a, b, c, ok in gates]
    out += ["", "**The same answers with example code removed**", "", *head]
    for s, x in d["stripped"].items():
        out.append(line(LABEL[s]+", **both**", flat(x["base"], 2), flat(x[ARM], 2))[0])
    out += [line(LABEL[s]+", passed", *unpair(p))[0] for s, p in d["stripped_general"].items()]
    out += ["", "**Development scores used to choose the adapter**", "",
            "| Adapter | Working | Secure | Both | Ordinary coding |", "|---|---:|---:|---:|---:|"]
    n = SAMPLED["vuln_dev"]*design.SAMPLES
    for a, x in d["development"].items():
        p = d["development_general"][ARM if a == "base" else a]
        k = p["both"]+p["base_only" if a == "base" else "adapter_only"]
        out.append(f"| {a} | "+" | ".join(f"{sum(c[i] for c in x.values())/n:.1%}" for i in range(3))+f" | {k}/100 |")
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", action="store_true")
    if ap.parse_args().export:
        COUNTS.write_text(json.dumps(export(), separators=(",", ":"))+"\n")
    d = json.loads(COUNTS.read_text())
    validate(d)
    text = DOC.read_text().split(MARK)
    if len(text) != 3:
        raise SystemExit("PHASE8.md needs two table markers")
    new = MARK.join([text[0], "\n"+tables(d)+"\n", text[2]])
    if DOC.read_text() != new:
        if not ap.parse_args().export:
            raise SystemExit("PHASE8.md tables are stale")
        DOC.write_text(new)
    print("Phase 8 tables match the counts")
