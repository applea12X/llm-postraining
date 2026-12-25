"""Reproduce the Phase 6 paired estimates using only public counts."""
import csv
from pathlib import Path

from phase5.plan import SEEDS
from phase5.report import FAMILIES, change
from .edited import ARMS, DRAWS
from .requirements import CHECKS

DOC = Path("PHASE6_GAINS.md")


def load(source):
    rows = {}
    with Path(f"phase6/{source}_gains.csv").open() as f:
        for r in csv.DictReader(f):
            if r["arm"] not in ARMS:
                continue
            key = r.pop("arm"), r.pop("operation"), int(r.pop("seed"))
            if key in rows or int(r["n"]) != (8 if source == "saved" else DRAWS):
                raise ValueError(f"Duplicate group or wrong denominator at {key}")
            rows[key] = {k: int(v) for k, v in r.items()}
    if rows.keys() != {(a, n, s) for a in ARMS for n in CHECKS for s in SEEDS}:
        raise ValueError("Missing model, operation or seed")
    return rows


def estimates():
    saved, revised = load("saved"), load("revised")
    yield "| Evaluation | Boundary change | Error change |"
    yield "|---|---:|---:|"
    for label, rows, field in [
        ("Published Phase 5", saved, "joint"),
        ("Saved answers, expanded inputs", saved, "retained"),
        ("Revised prompts, original inputs", revised, "revised"),
        ("Revised prompts, expanded inputs", revised, "revised_expanded"),
    ]:
        def rate(arm, name):
            group = [rows[arm, name, s] for s in SEEDS]
            return sum(r[field] for r in group) / sum(r["n"] for r in group)

        cells = []
        for category in ("bounds", "errors"):
            names = [n for n in CHECKS if FAMILIES[n] == category]
            cells.append(change(*({n: rate(a, n) for n in names} for a in ARMS)))
        yield f"| {label} | {cells[0]} | {cells[1]} |"


if __name__ == "__main__":
    table = "\n".join(estimates())
    print(table)
    if table not in DOC.read_text():
        raise SystemExit("Stale Phase 6 estimates")
