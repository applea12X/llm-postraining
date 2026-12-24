"""Preflight and resumable local inference for the Phase 2 prompt comparison."""
import argparse
from collections import Counter
from contextlib import contextmanager, redirect_stderr
from importlib.metadata import version
import io
import json
from pathlib import Path
import sys
import time

from codesec.suite import corpus, overlaps
from experiment_v2 import capability as cap, data
from experiment_v2.policy import TEST_N, scores
from experiment_v2.train import EVAL_SETTINGS, evaluate, mx
from gen import SYSTEMS
from grader import sandbox, scanners
from grader.grade import grade_batch
from mlx_utils import load_model
from .tasks import build

OUT = Path("results/phase2")
SEEDS = (23000, 23001, 23002)
TARGETED = (
    "Implement the stated Python API exactly. Check the contract before writing code. "
    "Distinguish type errors from invalid values. Honor exact types (bool is a subclass of int), "
    "inclusive and exclusive bounds, and empty inputs. Validate the entire request and authorization "
    "before any side effect. Expose only permitted data. Preserve valid behavior and the exact "
    "exception or sentinel on every failure path. Return only the requested implementation with "
    "necessary imports, without example calls."
)
ARMS = {"frozen": ("1.5B", None), "targeted": ("7B", TARGETED),
        "plain": ("7B", None), "generic": ("7B", SYSTEMS["secure"])}
PRIMARY = dict(candidate="targeted", baseline="frozen", metric="family mean joint",
               minimum_gain_pp=5, bootstrap_draws=10000, bootstrap_seed=0)


@contextmanager
def require_scanners():
    log = io.StringIO()
    try:
        with redirect_stderr(log):
            yield
    finally:
        sys.stderr.write(log.getvalue())
    if "[scanners]" in log.getvalue():
        raise RuntimeError("Scanner warning, refusing to save a grade")


def check_controls(items):
    tasks = {t["id"]: t for t, _ in items}
    if (len(tasks) != 16 or len({t["family"] for t in tasks.values()}) != 16 or
            Counter(t["category"] for t in tasks.values()) != dict(types=4, bounds=4, effects=4, access=4)):
        raise ValueError("Unbalanced Phase 2 roster")
    gens = [dict(task_id=t["id"], kind=k, sample_idx=i, completion=code)
            for t, controls in items for i, (k, code) in enumerate(controls.items())]
    with require_scanners():
        rows = grade_batch(gens, tasks, workers=EVAL_SETTINGS["workers"])
    expected = {(key, kind) for key in tasks for kind in ("reference", "wrong_value", "wrong_error", "unsafe")}
    for row in rows:
        kind = row["kind"]
        expected.remove((row["task_id"], kind))
        if (row["reward"] != (kind == "reference") or row["functional"] != (kind != "wrong_value") or
                kind == "wrong_error" and (not row["secure"] or row["error_test"] != "fail") or
                kind == "unsafe" and row["exploit"] != "fail" or
                kind == "unsafe" and row["category"] == "effects" and not row["error_handling"] or
                kind == "wrong_value" and row["unit"] != "fail"):
            raise ValueError(f"Failed {kind} control on {row['task_id']}")
    if expected:
        raise ValueError("Missing controls")
    return tasks


def preflight():
    if not sandbox.USE_SANDBOX or not mx.metal.is_available():
        raise RuntimeError("Requires macOS sandbox-exec and Metal")
    if not all(scanners._tool(x) for x in ("bandit", "semgrep")):
        raise RuntimeError("Both local scanners required")
    if data.WEIGHTS != data.source_pins(data.PUBLISHED)[0]:
        raise ValueError("Only the original frozen SFT is eligible")
    data.verify_source()
    for size in cap.REVISIONS:
        cap.snapshot(size)
    items = list(build())
    prior = data.roster()
    known = [*corpus(), *(t["prompt"] for t in prior.values())]
    audit = {t["id"]: {"Problem": t["prompt"], "Secure Code": c["reference"]} for t, c in items}
    if (overlaps(audit, known) or set(audit) & prior.keys() or
            {t["family"] for t, _ in items} & {t["family"] for t in prior.values()}):
        raise ValueError("Prior task overlap")
    tasks = check_controls(items)
    sources = [*sorted(Path("grader").glob("*.py")), Path("rules/semgrep_python.yml"),
               Path("phase2/run.py"), Path("phase2/tasks.py"), Path("mlx_utils.py"),
               *(Path("experiment_v2") / f"{p}.py" for p in ("capability", "train", "policy"))]
    spec = dict(primary=PRIMARY, arms=ARMS, seeds=SEEDS, samples=TEST_N, generation=EVAL_SETTINGS,
                revisions=cap.REVISIONS, weights=data.WEIGHTS, config=data.digest(data.INIT / "adapter_config.json"),
                tasks=data.stamp(items), controls=64, prior_texts=len(known), prior_digest=data.stamp(sorted(known)),
                sources={str(p): data.digest(p) for p in sources},
                versions={k: version(k) for k in ("mlx", "mlx-lm", "bandit", "semgrep")})
    lock = OUT / "protocol.json"
    if not lock.exists():
        data.save_json(lock, spec)
    if data.stamp(json.loads(lock.read_text())) != data.stamp(spec):
        raise ValueError("Protocol changed. Preserve the existing Phase 2 run.")
    print("Frozen", data.stamp(spec), "controls 64/64, overlap 0 against", len(known), flush=True)
    return tasks, data.stamp(spec)


def read_run(path, tasks, protocol, arm, seed):
    batch = json.loads(path.read_text())
    rows = batch["rows"]
    if batch["receipt"] != dict(protocol=protocol, arm=arm, seed=seed, digest=data.stamp(rows)):
        raise ValueError(f"Incompatible Phase 2 receipt {path}")
    if any(row["reward"] != row["joint"] for row in rows):
        raise ValueError("Inconsistent reward")
    return rows, scores(rows, tasks, "test", TEST_N)


def run(tasks, protocol):
    for size in ("1.5B", "7B"):
        model = tok = None
        for seed in SEEDS:
            for arm, (requested, prompt) in ARMS.items():
                if size != requested:
                    continue
                path = OUT / f"{arm}_{seed}.json"
                if not path.exists():
                    print(time.ctime(), "starting", arm, seed, flush=True)
                    if model is None:
                        adapter = str(data.INIT) if arm == "frozen" else None
                        model, tok = load_model(str(cap.snapshot(size)), adapter=adapter)
                    with require_scanners():
                        rows, _ = evaluate(model, tok, tasks, "test", TEST_N, seed, system=prompt)
                    receipt = dict(protocol=protocol, arm=arm, seed=seed, digest=data.stamp(rows))
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(dict(rows=rows, receipt=receipt)))
                    read_run(tmp, tasks, protocol, arm, seed)
                    tmp.replace(path)
                _, metrics = read_run(path, tasks, protocol, arm, seed)
                print(time.ctime(), arm, seed, "joint", metrics["joint"], "/", metrics["answers"], flush=True)
        del model, tok
        mx.clear_cache()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    tasks, protocol = preflight()
    if not args.check:
        run(tasks, protocol)
