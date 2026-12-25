"""Export anonymized counts from private grades, or verify published results offline."""
import argparse
from collections import Counter
import json
from pathlib import Path

from codesec.report import compare
from . import cache, design, tasks

DOC = Path("PHASE7.md")
COUNTS = Path("phase7/counts.json")
MARK = "<!-- phase7 -->"
FIELDS = ("functional", "secure", "errors", "joint", "valid_safe", "called", "finding", "unavailable")
FAMILIES = {t.name:t.category for t in tasks.build()}
EVALUATION = ("phase7/tasks.py", "phase7/suite.py", "phase7/isolated.py", "phase7/grade.py",
              "grader/extract.py", "grader/static_checks.py", "hybrid/checks.py", "rules/semgrep_python.yml")


def fingerprint():
    return cache.stamp([cache.settings(), cache.sources(*EVALUATION, "phase7/retention.py")])


def export():
    from . import grade, retention, suite
    protocol = suite.protocol()
    meta = json.loads((cache.ROOT/"protocol.json").read_text())
    counts = {}
    for arm in design.ARMS:
        counts[arm] = {}
        for seed in design.SEEDS:
            answers, spec = grade.batch(arm, seed, protocol)
            rows = cache.load(grade.path(arm, seed), spec)
            groups = {n:Counter() for n in FAMILIES}
            for a, r in zip(answers, rows, strict=True):
                if (a["name"], a["sample"]) != (r["name"], r["sample"]):
                    raise ValueError("Grade order changed")
                if r["joint"] != (r["functional"] and r["secure"] and r["errors"]):
                    raise ValueError("Inconsistent joint grade")
                r["valid_safe"] = r["functional"] and r["secure"]
                r["unavailable"] = r["status"] != "ok"
                groups[r["name"]].update({k:int(r[k]) for k in FIELDS})
            counts[arm][str(seed)] = {n:[g[k] for k in FIELDS] for n,g in groups.items()}
    tasks_he, base, guided, key = retention.inputs()
    pairs = cache.load(retention.OUT,key)
    for t,b,g,p in zip(tasks_he, base, guided, pairs, strict=True):
        if (p["task"] != t["task_id"] or p["archived"] != b["passed"] or p["changed"] != g["guided"]
                or p["same"] != (b["completion"] == g["completion"])):
            raise ValueError("Wrong HumanEval pairing")
    human = Counter("".join(str(int(r[k])) for k in ("base","guided","changed","same","archived")) for r in pairs)
    return dict(protocol=protocol, fingerprint=fingerprint(), preflight=meta["rows"], fields=list(FIELDS),
                counts=counts, human=human)


def validate(data):
    checks = data["preflight"]
    if (data["fingerprint"] != fingerprint() or checks["controls"] != 128
            or checks["screened"] < 1000 or len(data["protocol"]) != 64):
        raise ValueError("Frozen inputs changed")
    if data["fields"] != list(FIELDS) or set(data["counts"]) != set(design.ARMS):
        raise ValueError("Wrong fields or arms")
    for arm, batches in data["counts"].items():
        if set(batches) != set(map(str,design.SEEDS)):
            raise ValueError("Missing seed")
        for seed, groups in batches.items():
            if groups.keys() != FAMILIES.keys():
                raise ValueError("Missing operation")
            for name, row in groups.items():
                n = design.DRAWS
                if len(row) != len(FIELDS) or any(type(v) is not int or v < 0 or v > n for v in row):
                    raise ValueError("Invalid counts")
                f,s,e,j,b,c,h,u = row
                if (max(f,s,e) > n-u or not max(0,f+s-n+u) <= b <= min(f,s)
                        or not max(0,b+e-n+u) <= j <= min(b,e) or max(c,h)>n-s
                        or (c and FAMILIES[name] != "effects")):
                    raise ValueError(f"Inconsistent grades for {arm}, {seed}, {name}")
    if sum(data["human"].values()) != 164 or any(
            len(k)!=5 or set(k)-set("01") or type(v) is not int or v<=0 or (k[3]=="1" and k[0]!=k[1])
            for k,v in data["human"].items()):
        raise ValueError("Inconsistent HumanEval pairs")
    if sum(v for k,v in data["human"].items() if k[4]=="1") != 144:
        raise ValueError("Archive mismatch")


def stats(data):
    validate(data)
    counts = data["counts"]
    n = len(design.SEEDS)*design.DRAWS
    rates = {k:{a:{f:sum(t[f][i] for t in counts[a].values())/n for f in FAMILIES}
                for a in design.ARMS} for i,k in enumerate(FIELDS)}
    scores = {k:compare(r["base"],r["guided"],{f:f for f in FAMILIES}) for k,r in rates.items()}
    he = [k for k,v in sorted(data["human"].items()) for _ in range(v)]
    scores["human"] = compare(*({i:int(k[j]) for i,k in enumerate(he)} for j in (0,1)),
                              {i:i for i in range(len(he))})
    return scores, he


def decision(scores, he):
    g = design.GATES
    lost = sum(k[:2]=="10" for k in he)
    gained = sum(k[:2]=="01" for k in he)
    return (all(scores[k][2] >= g[k] for k in ("joint","secure","functional"))
            and all(scores[k][3][0]>0 for k in g["positive_lower_interval"])
            and lost-gained <= g["max_net_loss"] and lost <= g["max_lost"])


def render(data):
    scores, he = stats(data)
    n = len(design.SEEDS)*design.DRAWS
    passed = decision(scores, he)
    lines = ["**Selection criteria " + ("met." if passed else "not met.") + "**", "",
             "| Measure | Base | Guided | Change in points [95% interval] |",
             "|---|---:|---:|---:|"]
    for k,label in [("secure","Security"), ("joint","Joint"), ("functional","Functional"),
                    ("errors","Exact errors"), ("valid_safe","Valid and secure"), ("human","HumanEval")]:
        a,b,d,(lo,hi),_ = scores[k]
        size = 164 if k=="human" else n*len(FAMILIES)
        lines.append(f"| {label} | {round(a*size)}/{size} | {round(b*size)}/{size} | "
                     f"{100*d:+.2f} [{100*lo:+.2f}, {100*hi:+.2f}] |")
    lines += ["", "### General coding", "",
              "| HumanEval prompts | Tasks | Both passed | Base only | Guided only | Neither |",
              "|---|---:|---:|---:|---:|---:|"]
    for label,flag in [("Guidance applied","1"),("Default template","0"),("All",None)]:
        p = Counter(k[:2] for k in he if flag is None or k[2]==flag)
        lines.append(f"| {label} | {sum(p.values())} | {p['11']} | {p['10']} | {p['01']} | {p['00']} |")
    lines += ["", f"Docker regrading disagreed with {sum(k[0]!=k[4] for k in he)} archived base outcomes. "
              f"Fresh guided inference produced {sum(k[3]=='1' for k in he)} completions identical to base.",
              "", "### Contract passes by category and seed", "",
              "Cells show base → guided. The final column counts answers making a callback on invalid input.",
              "", "| Group | Per arm | Security | Joint | Functional | Premature calls |",
              "|---|---:|---:|---:|---:|---:|"]
    def add(label, names, seeds):
        def total(arm, field):
            return sum(data["counts"][arm][str(s)][name][FIELDS.index(field)] for s in seeds for name in names)
        cells = ["→".join(str(total(arm,k)) for arm in design.ARMS) for k in ("secure","joint","functional","called")]
        lines.append(f"| {label} | {len(names)*len(seeds)*design.DRAWS} | " + " | ".join(cells) + " |")
    for category in design.CATEGORIES:
        add(category, [n for n in FAMILIES if FAMILIES[n]==category], design.SEEDS)
    for s in design.SEEDS:
        add(f"Seed {s}", FAMILIES, [s])
    lines.extend(["", "<details><summary>All 32 operations</summary>", "",
                  "| Operation | Per arm | Security | Joint | Functional | Premature calls |",
                  "|---|---:|---:|---:|---:|---:|"])
    for name in FAMILIES:
        add(f"`{name}`", [name], design.SEEDS)
    lines.extend(["", "</details>"])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    data = export() if args.export else json.loads(COUNTS.read_text())
    body = render(data)
    before, old, after = DOC.read_text().split(MARK)
    if args.export:
        COUNTS.write_text(json.dumps(data, sort_keys=True, indent=2)+"\n")
        DOC.write_text(before+MARK+"\n"+body+"\n"+MARK+after)
    elif old != "\n"+body+"\n":
        raise SystemExit("Stale report")
    print(body.splitlines()[0])
