"""Compare the selected V2 runs and frozen contract SFT on the versioned local tests."""
import argparse
import json
from statistics import mean, stdev

from grader.grade import read_jsonl, write_jsonl
from . import data
from .policy import METHODS, SEEDS, STEPS, TEST_N, VALID_N, scores, select


def verify_arm(method, seed, tasks):
    if method not in METHODS or seed not in SEEDS:
        raise ValueError("Unexpected arm")
    folder = data.ADAPTERS / method / str(seed)
    logs = data.RESULTS / method / str(seed)
    record = json.loads((folder / "training.json").read_text())
    wanted = dict(method=method, seed=seed, steps=list(STEPS), valid_n=VALID_N,
                  manifest=data.digest(data.DATA / "manifest.json"), init=data.WEIGHTS,
                  weights=data.digest(folder / "adapters.safetensors"),
                  config=data.digest(folder / "adapter_config.json"))
    if any(record[k] != v for k, v in wanted.items()):
        raise ValueError("Adapter does not match V2 inputs")
    history = {s: scores(read_jsonl(logs / f"validation_{s}.jsonl"), tasks, "valid", VALID_N)
               for s in STEPS}
    best = select(history)
    if record["kept_step"] != best or any(history[s] != record["history"][str(s)] for s in STEPS):
        raise ValueError("Validation selection mismatch")
    if record["weights"] != (data.digest(folder / f"step_{best}.safetensors") if best else data.WEIGHTS):
        raise ValueError("Selected weights mismatch")
    return folder, record


def report(rows, regression=False):
    labels = ("contracts", *METHODS)
    if {(x["method"], x["seed"]) for x in rows} != {(m, s) for m in labels for s in SEEDS} or len(rows) != len(labels)*len(SEEDS):
        raise ValueError("Incomplete comparison")
    title = ("# V2 training-prompt retention diagnostic" if regression else "# V2 local comparison")
    lines = [title, "",
             "Primary metric is the mean of family joint rates. Other columns count answers. "
             "Each seed uses matched sampling across methods. Step zero is the original SFT.", "",
             "| Method | Seed | Step | Joint by family | Joint | Functional | Security | Error handling |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        s = row["scores"]
        lines.append(f"| {row['method']} | {row['seed']} | {row['step']} | {s['macro']:.1%} | "
                     f"{s['joint']}/{s['answers']} | {s['functional']}/{s['answers']} | "
                     f"{s['secure']}/{s['answers']} | {s['error_handling']}/{s['error_assessed']} |")
    lines.extend(["", "## Paired differences across seeds", "",
                  "Means and sample standard deviations are in percentage points. Three seeds give a rough "
                  "estimate of variability. Training and sampling both vary.", "",
                  "| Method | Mean joint by family | SD | Change vs frozen SFT | Change vs continued SFT |",
                  "|---|---:|---:|---:|---:|"])
    rates = {(r["method"], r["seed"]): r["scores"]["macro"] for r in rows}
    for method in labels:
        values = [rates[method, s] for s in SEEDS]
        diffs = [mean(rates[method, s] - rates[base, s] for s in SEEDS) for base in ("contracts", "sft")]
        lines.append(f"| {method} | {mean(values):.1%} | {100*stdev(values):.1f} | "
                     f"{100*diffs[0]:+.1f} | {100*diffs[1]:+.1f} |")
    if "families" in rows[0]["scores"]:
        lines.extend(["", "## Mean joint rate by family", "",
                      "| Family | Frozen SFT | Continued SFT | DPO | GRPO |",
                      "|---|---:|---:|---:|---:|"])
        for family in sorted(rows[0]["scores"]["families"]):
            means = [mean(r["scores"]["families"][family] for r in rows if r["method"] == m)
                     for m in labels]
            lines.append(f"| {family} | " + " | ".join(f"{v:.1%}" for v in means) + " |")
    return "\n".join(lines) + "\n"


def compare(regression=False):
    from mlx_utils import load_model
    from .train import EVAL_SETTINGS, evaluate

    tasks, _, _, routes = data.load()
    # Verify every run before sampling any local test answers.
    arms = {(m, s): verify_arm(m, s, tasks) for m in METHODS for s in SEEDS}
    dest = data.RESULTS / ("retention" if regression else "comparison")
    split, n = ("retention", 2) if regression else ("test", TEST_N)
    if regression:
        tasks = {k: dict(tasks[k], split=split) for k, route in routes.items() if route == "solved"}
    dest.mkdir(parents=True, exist_ok=True)
    results = []
    for seed in SEEDS:
        frozen_rows = None
        for method in ("contracts", *METHODS):
            folder, meta = ((data.INIT, dict(weights=data.WEIGHTS, kept_step=0)) if method == "contracts"
                            else arms[method, seed])
            spec = dict(method=method, seed=seed, weights=meta["weights"], step=meta["kept_step"],
                        manifest=data.digest(data.DATA / "manifest.json"), samples=n, split=split,
                        generation=EVAL_SETTINGS)
            path = dest / f"{method}_{seed}.jsonl"
            receipt = path.with_suffix(".json")
            if not receipt.exists() and not path.exists():
                if frozen_rows is not None and spec["step"] == 0 and spec["weights"] == data.WEIGHTS:
                    rows = frozen_rows
                else:
                    model, tok = load_model(adapter=str(folder))
                    rows, _ = evaluate(model, tok, tasks, split, n, 22000 + seed)
                    del model, tok
                write_jsonl(path, rows)
                data.save_json(receipt, dict(**spec, sha256=data.digest(path)))
            if json.loads(receipt.read_text()) != dict(**spec, sha256=data.digest(path)):
                raise ValueError("Mismatched cached comparison")
            rows = read_jsonl(path)
            if method == "contracts":
                frozen_rows = rows
            results.append(dict(**spec, scores=scores(rows, tasks, split, n)))
    output = report(results, regression)
    (dest / "report.md").write_text(output)
    print(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--retention", action="store_true")
    compare(parser.parse_args().retention)
