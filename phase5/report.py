"""Verify public aggregate tables with the standard library. Export requires private grades."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path

from codesec.report import compare
from .plan import ARMS, BUDGET, SEEDS, SOURCES
from .tasks import build

OUT = Path("phase5/counts.json")
DOC = Path("PHASE5.md")
MARK = "<!-- phase5-results -->"
NAMES = dict(base="Unchanged 7B", custom="Custom only", external="External only", hybrid="Hybrid")
KEYS = ("functional","secure","error_handling","joint")
FAMILIES = {t["family"]: t["category"] for t, _ in build()}


def export():
    from . import run
    key, tasks, *_ = run.prepare()
    batches = run.compare(tasks, key, False)
    counts = {}
    losses = {}
    protocol = json.loads((run.ROOT/"protocol.json").read_text())
    for arm, batches_by_seed in batches.items():
        counts[arm] = {}
        for seed in SEEDS:
            table = {}
            for tid, t in tasks.items():
                rows = [r for r in batches_by_seed[seed] if r["task_id"] == tid]
                table[t["family"]] = [sum(int(r[k]) for r in rows) for k in KEYS]
            counts[arm][str(seed)] = table
        if arm in SOURCES:
            log = json.loads((run.ROOT/f"{arm}.json").read_text())
            losses[arm] = log["valid"]
    patterns = Counter("".join(str(int(r["passed"])) for r in group)
                       for group in zip(*(batches[a]["human"] for a in ARMS), strict=True))
    return dict(protocol=key, budgets=protocol["budgets"], counts=counts, validation=losses,
                fields=list(KEYS), human=patterns,
                timeouts={a:sum(r["timeout"] for r in batches[a]["human"]) for a in ARMS})


def validate(d):
    if d["fields"] != list(KEYS) or set(d["counts"]) != set(ARMS):
        raise ValueError("Wrong measures or models")
    if (any(len(p) != len(ARMS) or set(p)-set("01") or type(n) is not int or n <= 0
            for p,n in d["human"].items()) or sum(d["human"].values()) != 164):
        raise ValueError("Invalid HumanEval pairs")
    for arm in ARMS:
        if arm in SOURCES:
            b = d["budgets"][arm]
            if sum(b["tokens"].values()) != BUDGET or set(b["tokens"]) != set(SOURCES[arm]):
                raise ValueError("Unmatched training data")
            v = d["validation"][arm]
            if set(v) != {"0","16","48","96"} or any(set(group) != set(SOURCES["hybrid"])
                    or not all(math.isfinite(x) and x >= 0 for x in group.values()) for group in v.values()):
                raise ValueError("Invalid validation losses")
        if set(d["counts"][arm]) != set(map(str, SEEDS)):
            raise ValueError("Missing seed")
        for table in d["counts"][arm].values():
            if table.keys() != FAMILIES.keys():
                raise ValueError("Missing operation")
            for row in table.values():
                if (len(row) != 4 or any(type(v) is not int or not 0 <= v <= 8 for v in row)
                        or min(row[:3]) < row[3] or row[3] < sum(row[:3])-16):
                    raise ValueError("Impossible pass counts")


def change(a, b):
    _, _, diff, (lo, hi), _ = compare(a, b, {k:k for k in a})
    return f"{100*diff:+.2f} [{100*lo:+.2f}, {100*hi:+.2f}]"


def render(d):
    validate(d)
    patterns = [p for p, n in sorted(d["human"].items()) for _ in range(n)]
    he = {arm:{k:int(p[i]) for k,p in enumerate(patterns)} for i,arm in enumerate(ARMS)}
    joint = {}
    lines = ["| Model | Functional | Security | Error handling | Joint | HumanEval |",
             "|---|---:|---:|---:|---:|---:|"]
    for a in ARMS:
        tables = d["counts"][a].values()
        n = [sum(r[i] for t in tables for r in t.values()) for i in range(4)]
        joint[a] = {f:sum(t[f][-1] for t in tables)/24 for f in FAMILIES}
        h = sum(he[a].values())
        lines.append(f"| {NAMES[a]} | {n[0]/384:.2%} | {n[1]/384:.2%} | {n[2]/384:.2%} | "
                     f"{n[3]}/384 ({n[3]/384:.2%}) | {h}/164 ({h/164:.2%}) |")
    lines += ["", "### Paired changes in percentage points", "",
              "| Difference | Joint [95% interval] | HumanEval [95% interval] | Operations won / tied / lost |",
              "|---|---:|---:|---:|"]
    for b, a in [("custom","base"),("external","base"),("hybrid","base"),("hybrid","custom"),("hybrid","external")]:
        diffs = [joint[b][f]-joint[a][f] for f in FAMILIES]
        wins = sum(x > 0 for x in diffs)
        losses = sum(x < 0 for x in diffs)
        lines.append(f"| {NAMES[b]} minus {NAMES[a]} | {change(joint[a],joint[b])} | {change(he[a],he[b])} | "
                     f"{wins} / {16-wins-losses} / {losses} |")
    lines += ["", "### Joint passes by category and generation seed", "",
              "| Group | Unchanged 7B | Custom only | External only | Hybrid |",
              "|---|---:|---:|---:|---:|"]
    for group in sorted(set(FAMILIES.values())):
        cells = [sum(t[f][-1] for t in d["counts"][a].values() for f in FAMILIES if FAMILIES[f]==group)
                 for a in ARMS]
        lines.append(f"| {group} | "+" | ".join(f"{n}/96" for n in cells)+" |")
    for seed in SEEDS:
        cells = [sum(r[-1] for r in d["counts"][a][str(seed)].values()) for a in ARMS]
        lines.append(f"| Seed {seed} | "+" | ".join(f"{n}/128" for n in cells)+" |")
    lines += ["", "### Validation loss by source", "",
              "Each cell shows masked token loss before training and after update 96. Lower is better.", "",
              "| Model | Local | OpenCodeInstruct | SafeCoder |", "|---|---:|---:|---:|"]
    for a in SOURCES:
        v = d["validation"][a]
        lines.append(f"| {NAMES[a]} | " + " | ".join(f"{v['0'][s]:.3f} → {v['96'][s]:.3f}" for s in
                                                    ("local","clean","safe"))+" |")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    d = export() if args.export else json.loads(OUT.read_text())
    body = render(d)
    before, _, after = DOC.read_text().split(MARK)
    text = before + MARK + "\n" + body + "\n" + MARK + after
    if args.export:
        OUT.write_text(json.dumps(d, sort_keys=True, indent=2)+"\n")
        DOC.write_text(text)
    elif text != DOC.read_text():
        raise SystemExit("Stale comparison")
    print("Verified Phase 5 tables")
