"""Compare DPO and GRPO with Round 5 and the contract SFT. Development data only.

Reuses the archived answers for base, Round 5 and SFT. Only the two new adapters are sampled,
with the same prompts, seeds and generation settings.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

import contract_eval as ev
from codesec import suite
from codesec import __main__ as pilot
from codesec.report import compare
from grader.grade import load_tasks, read_jsonl

NEW = {"dpo": Path("adapters/dpo"), "grpo": Path("adapters/grpo")}
OLD = dict(ev.MODELS)
MODELS = {**OLD, **NEW}
TITLES = {"base": "Base", "r5": "Round 5", "contracts": "SFT", "dpo": "DPO", "grpo": "GRPO"}
SFT_RESULTS = ev.WORK
OUT = Path("results/rl")


def verify():
    ev.verify_training()
    init = pilot.fingerprint(OLD["contracts"] / "adapters.safetensors")
    for label, path in NEW.items():
        stamp = json.loads((path / "training.json").read_text())
        if (stamp["method"] != label or stamp["init"] != init
                or stamp["weights"] != pilot.fingerprint(path / "adapters.safetensors")
                or stamp["manifest"] != pilot.fingerprint(ev.OUT / "manifest.json")):
            raise ValueError(f"{label} adapter does not match its training record")


def external():
    lock, dev, old = ev.dev_protocol()  # still the three-model roster here
    ev.MODELS = MODELS
    adapters = {k: v for k, v in MODELS.items() if v}
    spec = pilot.protocol(pilot.DEFAULT_BASE, adapters, "grpo", lock, "exploratory")
    parent = pilot.OUT / "exploratory"
    source, dest = parent / suite.digest(old), parent / suite.digest(spec)
    if dict(spec, adapters=old["adapters"], primary=old["primary"]) != old:
        raise ValueError("Cannot reuse controls across protocol changes")
    if json.loads((source / "protocol.json").read_text()) != old:
        raise ValueError("Cached protocol mismatch")
    for label in OLD:
        pilot.evaluate(dev, source / label, None, None)  # verifies a complete roster, no sampling
        for path in sorted((source / label).glob("*.json")):
            batch, target = json.loads(path.read_text()), dest / label / path.name
            if not target.exists():
                suite.save(target, batch)
            elif json.loads(target.read_text()) != batch:
                raise ValueError("Conflicting cached batches")
    flags = [x for k, v in adapters.items() for x in ("--adapter", f"{k}={v}")]
    ev.run("-m", "codesec", "dev", "--exploratory", *flags, "--primary", "grpo")
    if json.loads((dest / "protocol.json").read_text()) != spec:
        raise ValueError("Pilot settings changed")
    rows = json.loads((SFT_RESULTS / "exploratory.json").read_text())["models"]
    rows.update({m: ev.cleaned_scores(dest, dev, m, lock["image"]) for m in NEW})
    (OUT / "exploratory.json").write_text(json.dumps(dict(protocol=dest.name, models=rows), indent=2) + "\n")


def evaluate():
    OUT.mkdir(parents=True, exist_ok=True)
    external()
    ev.WORK = OUT  # new samples go to results/rl; the SFT results stay untouched
    for label, path in NEW.items():
        ev.internal(label)
        ev.run("humaneval.py", "--n", "40", "--adapter", path, "--out", OUT / f"humaneval_{label}.json")
    for label in NEW:
        ev.internal(label, legacy=True)


def report():
    ev.MODELS = MODELS
    new = {k: t for k, t in load_tasks(path=ev.TASKS).items() if t["split"] == "test"}
    old = {k: t for k, t in load_tasks().items() if t["split"] == "test"}
    ext = json.loads((OUT / "exploratory.json").read_text())
    lock = json.loads(suite.EXPLORATORY_LOCK.read_text())
    dev = {k for k, v in lock["assignments"].items() if v == "dev"}
    raw, legacy, human = {}, {}, {}
    for m in MODELS:
        folder = OUT if m in NEW else SFT_RESULTS
        raw[m] = read_jsonl(folder / f"{m}.graded.jsonl")
        legacy[m] = read_jsonl(folder / f"legacy_{m}.graded.jsonl")
        ev.check_rows(raw[m], new, m)
        ev.check_rows(legacy[m], old, m)
        path = Path("results") if m in ("base", "r5") else folder
        human[m] = json.loads((path / f"humaneval_{m}.json").read_text())["results"]
        if [r["task_id"] for r in human[m]] != [f"HumanEval/{i}" for i in range(40)]:
            raise ValueError("Unexpected HumanEval task roster")
        if Counter(r["id"] for r in ext["models"][m]) != Counter({k: ev.N for k in dev}):
            raise ValueError("Incomplete external results")

    lines = ["# DPO and GRPO compared with Round 5 and SFT", "",
             "Scores count answers, eight per task and model except HumanEval (one greedy answer). "
             "One training seed per method. Development tasks only.", "",
             "| Check | " + " | ".join(TITLES[m] for m in MODELS) + " |",
             "|---|" + "---:|" * len(MODELS)]

    def metric(name, data, success, include=lambda r: True):
        cells = []
        for m in MODELS:
            rows = [r for r in data[m] if include(r)]
            passed = sum(bool(success(r)) for r in rows)
            cells.append(f"{passed}/{len(rows)} ({passed / len(rows):.1%})")
        lines.append(f"| {name} | " + " | ".join(cells) + " |")

    for title, field in [("valid inputs", "functional"), ("security checks", "secure"),
                         ("error handling", "error_handling"), ("all three", "reward")]:
        metric("New tasks · " + title, raw, lambda r: r[field])
    for category in ("sqli", "bounds", "validation"):
        metric(f"New tasks · {category}, all three", raw, lambda r: r["reward"],
               lambda r: r["category"] == category)
    metric("Earlier tasks · functional", legacy, lambda r: r["functional"], lambda r: r["category"] != "archive")
    metric("Earlier tasks · joint", legacy, lambda r: r["reward"], lambda r: r["category"] != "archive")
    metric("Archive tasks · joint", legacy, lambda r: r["reward"], lambda r: r["category"] == "archive")
    for key in ("raw", "cleaned"):
        metric(f"CodeSecEval · {key}, functional", ext["models"], lambda r: r[key][1] == "pass")
        metric(f"CodeSecEval · {key}, joint", ext["models"], lambda r: r[key] == ["pass", "pass"])
    metric("HumanEval, first 40", human, lambda r: r["passed"])
    distinct = [len({(r["task_id"], r["completion"]) for r in raw[m]}) for m in MODELS]
    lines.append("| Distinct answers on new tasks (of 96) | " + " | ".join(map(str, distinct)) + " |")

    lines += ["", "## Change in joint pass rate", "",
              "95% intervals from 10,000 paired family bootstrap draws. They leave out training-seed "
              "variation, and with few families they are sensitive to single families.", "",
              "| Suite | Families | Comparison | Change (pp) | 95% interval (pp) |", "|---|---:|---|---:|---:|"]
    suites = [
        ("New tasks", raw, "task_id", lambda r: r["reward"], {k: t["family"] for k, t in new.items()}),
        ("Earlier tasks", legacy, "task_id", lambda r: r["reward"],
         {k: k for k, t in old.items() if t["category"] != "archive"}),
        ("CodeSecEval, raw", ext["models"], "id", lambda r: r["raw"] == ["pass", "pass"],
         {k: lock["groups"][k] for k in dev}),
    ]
    for title, data, key, success, groups in suites:
        rate = {m: {k: sum(bool(success(r)) for r in data[m] if r[key] == k) / ev.N for k in groups}
                for m in MODELS}
        for a, b in [("r5", "dpo"), ("r5", "grpo"), ("contracts", "dpo"), ("contracts", "grpo"), ("dpo", "grpo")]:
            _, _, change, ci, families = compare(rate[a], rate[b], groups)
            lines.append(f"| {title} | {families} | {TITLES[b]} − {TITLES[a]} | {100 * change:+.1f} | "
                         f"{100 * ci[0]:+.1f} to {100 * ci[1]:+.1f} |")
    lines += ["", "Each earlier task counts as its own family.", "", "## New tasks by operation (joint, of 16)", "",
              "| Operation | " + " | ".join(TITLES[m] for m in MODELS) + " |", "|---|" + "---:|" * len(MODELS)]
    for family in sorted({t["family"] for t in new.values()}):
        lines.append(f"| {family} | " + " | ".join(
            str(int(sum(r["reward"] for r in raw[m] if new[r["task_id"]]["family"] == family)))
            for m in MODELS) + " |")
    lines += ["", f"CodeSecEval protocol `{ext['protocol']}`.", ""]
    (OUT / "report.md").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["eval", "report"])
    stage = parser.parse_args().stage
    verify()
    if stage == "eval":
        evaluate()
    report()
