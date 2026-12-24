"""Export private grades to aggregate counts or verify the published tables offline."""
import argparse
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

from codesec.report import compare
from grader.extract import extract_code, parse
from phase4 import tasks as phase4
from .probes import build

STEPS = ("0", "15", "30", "45")
FILE = Path("checkpoint_study/counts.json")
DOC = Path("CHECKPOINT_STUDY.md")
MARK = "<!-- checkpoint-tables -->"


def syntax(text, funcs):
    tree = parse(extract_code(text, funcs))
    return ast.dump(tree) if tree and tree.body else None


def features(rows, funcs):
    trees = [parse(extract_code(r["completion"], funcs)) for r in rows]
    valid = [t for t in trees if t and t.body]
    return dict(parsed=len(valid), unique=len({ast.dump(t) for t in valid}),
                negated=sum(any(isinstance(n, ast.If) and isinstance(n.test, ast.UnaryOp)
                                and isinstance(n.test.op, ast.Not) for n in ast.walk(t)) for t in valid),
                pending=sum(any(isinstance(n, ast.Name) and n.id == "pending" for n in ast.walk(t))
                            for t in valid))


def probe_counts(rows):
    tasks = {t["id"]: (t, code) for t, code in build()}
    by_id = {r["task_id"]: r for r in rows}
    if len(rows) != len(tasks) or by_id.keys() != tasks.keys():
        raise ValueError("Incomplete probes")
    result = {}
    for tid, (t, code) in tasks.items():
        r = by_id[tid]
        key = t["split"] + "_" + t["variant"]
        group = result.setdefault(key, Counter())
        group["n"] += 1
        group["pass"] += r["passed"]
        tree = syntax(r["completion"], t["funcs"])
        group["reference"] += tree == syntax(code, t["funcs"])
        if "original" in t:
            original = by_id[t["original"]]
            if r["passed"] and r["passes_original"]:
                raise ValueError("Incompatible requirements both passed")
            group["old"] += r["passes_original"]
            group["same"] += tree is not None and tree == syntax(original["completion"], t["funcs"])
            group["both"] += r["passed"] and original["passed"]
            group["original_pass"] += original["passed"]
    return result


def transfer_counts(tasks, rows):
    from phase4.report import callback_check, callback_probes
    probes = callback_probes()
    counts = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for tid, t in tasks.items():
            name = t["family"]
            group = [r for r in rows if r["task_id"] == tid]
            stats = {k: sum(int(r[k]) for r in group) for k in ("joint", "functional", "secure", "error_handling")}
            stats.update(features(group, t["funcs"]), n=len(group))
            if name in probes:
                flags = list(pool.map(lambda r: callback_check(r, t, probes[name]), group))
                stats.update(tested=sum(v is not None for v in flags), called=flags.count(1))
            counts[name] = stats
    return counts


def export():
    from .run import collect, setup, transfer
    from .rename import collect as renamed
    tasks, key, study = setup()
    human = collect("human", study, generate=False)
    edited = collect("probes", study, generate=False)
    local = transfer(tasks, key, study, generate=False)
    patterns = Counter("".join(str(int(r["passed"])) for r in rs)
                       for rs in zip(*(human[int(s)] for s in STEPS), strict=True))
    return dict(human=patterns, renamed=renamed(study, generate=False),
                timeouts={s: sum(r["timeout"] for r in human[int(s)]) for s in STEPS},
                probes={s: probe_counts(edited[int(s)]) for s in STEPS},
                transfer={s: transfer_counts(tasks, local[int(s)]) for s in STEPS})


def validate(data):
    patterns = data["human"]
    if (any(len(k) != 4 or set(k) - set("01") or type(n) is not int or n < 1 for k, n in patterns.items())
            or sum(patterns.values()) != 164):
        raise ValueError("Invalid HumanEval pairing")
    expected = Counter(t["split"] + "_" + t["variant"] for t, _ in build())
    families = {t["family"]: t["category"] for t, _ in phase4.build()}
    bounds = {t["family"] for t, _ in build() if t["variant"] == "boundary"}
    for key in ("timeouts", "probes", "transfer", "renamed"):
        if set(data[key]) != set(STEPS):
            raise ValueError("Missing checkpoint")
    for s in STEPS:
        if data["renamed"][s].keys() != bounds:
            raise ValueError("Invalid renamed roster")
        for outcome in data["renamed"][s].values():
            if (outcome.keys() != {"old", "original", "changed"} or not set(outcome.values()) <= {0, 1}
                    or outcome["old"] + outcome["changed"] > 1):
                raise ValueError("Invalid renamed pair")
        if not 0 <= data["timeouts"][s] <= 164:
            raise ValueError("Invalid timeouts")
        groups = data["probes"][s]
        if {k: g["n"] for k, g in groups.items()} != expected:
            raise ValueError("Unexpected probe groups")
        for key, g in groups.items():
            if any(type(v) is not int or not 0 <= v <= g["n"] for v in g.values()):
                raise ValueError("Invalid probe count")
            if not key.endswith("_original"):
                if g["old"] + g["pass"] > g["n"] or g["both"] > min(g["pass"], g["original_pass"]):
                    raise ValueError("Invalid matched outcomes")
        ops = data["transfer"][s]
        if ops.keys() != families.keys():
            raise ValueError("Invalid transfer roster")
        for name, g in ops.items():
            if (g["n"] != 24 or any(type(v) is not int or not 0 <= v <= 24 for v in g.values())
                    or g["joint"] > min(g["functional"], g["secure"], g["error_handling"])
                    or max(g["unique"], g["negated"], g["pending"]) > g["parsed"]
                    or families[name] == "effects" and g["called"] > g["tested"]):
                raise ValueError("Invalid transfer count")


def contrast(a, b):
    _, _, diff, (lo, hi), _ = compare(a, b, {k: k for k in a})
    return f"{100*diff:+.2f} [{100*lo:+.2f}, {100*hi:+.2f}]"


def render(data):
    validate(data)
    patterns = [k for k, n in sorted(data["human"].items()) for _ in range(n)]
    he = {s: {i: int(k[j]) for i, k in enumerate(patterns)} for j, s in enumerate(STEPS)}
    local = data["transfer"]
    joint = {s: {k: v["joint"]/24 for k, v in local[s].items()} for s in STEPS}
    lines = ["| Update | HumanEval | Gained / lost vs base | Phase 4 joint | Functional | Security | Errors |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for s in STEPS:
        gains = sum(he[s][i] > v for i, v in he["0"].items())
        losses = sum(he[s][i] < v for i, v in he["0"].items())
        h = sum(he[s].values())
        scores = [sum(g[k] for g in local[s].values()) for k in ("joint", "functional", "secure", "error_handling")]
        lines.append(f"| {s} | {h}/164 ({h/164:.1%}) | {gains} / {losses} | {scores[0]}/384 ({scores[0]/384:.1%}) | "
                     + " | ".join(f"{v/384:.1%}" for v in scores[1:]) + " |")
    lines += ["", "| Difference in percentage points | HumanEval [95% interval] | Phase 4 joint [95% interval] |",
              "|---|---:|---:|"]
    for b, a in [("15", "0"), ("30", "0"), ("45", "0"), ("15", "45"), ("30", "45")]:
        lines.append(f"| {b} minus {a} | {contrast(he[a], he[b])} | {contrast(joint[a], joint[b])} |")
    lines += ["", "### Original prompts and one-rule edits", "",
              "Original columns count passes and exact matches to the reference syntax tree. "
              "Edit columns count passes under the new rule and answers that passed the old tests instead.", "",
              "| Update | Families | Original pass / match | Exception pass / old | Count pass / old | Boundary pass / old |",
              "|---|---|---:|---:|---:|---:|"]
    for s in STEPS:
        for split in ("train", "valid"):
            cells = []
            for variant in ("original", "exception", "count", "boundary"):
                g = data["probes"][s][split+"_"+variant]
                second = g["reference" if variant == "original" else "old"]
                cells.append(f"{g['pass']} / {second} of {g['n']}")
            lines.append(f"| {s} | {split} | " + " | ".join(cells) + " |")
    lines += ["", "### Boundary edits after renaming the function", "",
              "| Update | Original passes | Edited passes | Old rule on edit |",
              "|---|---:|---:|---:|"]
    for s in STEPS:
        totals = sum((Counter(d) for d in data["renamed"][s].values()), Counter())
        lines.append(f"| {s} | {totals['original']}/8 | {totals['changed']}/8 | {totals['old']}/8 |")
    lines += ["", "### Phase 4 implementation patterns", "",
              "| Update | Distinct trees / parsed | Negated if | Uses pending | Answers making forbidden calls¹ |",
              "|---|---:|---:|---:|---:|"]
    for s in STEPS:
        total = sum((Counter(d) for d in local[s].values()), Counter())
        lines.append(f"| {s} | {total['unique']} / {total['parsed']} | {total['negated']} | "
                     f"{total['pending']} | {total['called']} / {total['tested']} |")
    lines += ["", "¹ Each answer counts once if any invalid input triggered a callback. "
              "Other columns cover all operations. Distinct trees are counted within each operation across 24 draws."]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true")
    args = parser.parse_args()
    counts = export() if args.export else json.loads(FILE.read_text())
    tables = render(counts)
    before, _, after = DOC.read_text().split(MARK)
    report = before + MARK + "\n" + tables + "\n" + MARK + after
    if args.export:
        FILE.write_text(json.dumps(counts, indent=2, sort_keys=True) + "\n")
        DOC.write_text(report)
    elif report != DOC.read_text():
        raise SystemExit("Stale checkpoint tables")
    print("Verified checkpoint tables")
