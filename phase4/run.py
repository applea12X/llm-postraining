"""Train a new LoRA once and evaluate three fixed checkpoints on a new local roster."""
import argparse
from collections import Counter
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from codesec import suite
from experiment_v2 import capability as cap, data
from experiment_v2.train import EVAL_SETTINGS, evaluate, mx
from grader.grade import grade_batch, read_jsonl
from mlx_utils import load_model
from phase2.run import read_run, require_scanners
from phase3 import tasks as training
from phase3.checks import check_overlap, roles
from phase3.prepare import DATASET
from .tasks import build

ROOT = Path("results/phase4")
ADAPTER = Path("adapters/phase4_7b_sft")
CONFIG = Path("configs/phase4-sft.yaml")
SEEDS = (25000, 25001, 25002)
ARMS = {"base": "7B", "sft": "7B", "frozen": "1.5B"}
STEPS = 45


def verify_inputs(items):
    manifest = json.loads((DATASET / "manifest.json").read_text())
    previous = list(training.build())
    if manifest["protocol"]["tasks"] != data.stamp(previous) or manifest["protocol"]["models"] != roles():
        raise ValueError("Unexpected Phase 3 source or checkpoint")
    names = {t["family"] for t, _ in previous}
    texts = [t["prompt"] for t, _ in previous] + [s for _, controls in previous for s in controls.values()]
    for name, n in {"sft/train": 72, "sft/valid": 24, "dpo/train": 108, "dpo/valid": 36}.items():
        path = DATASET / (name + ".jsonl")
        rows = read_jsonl(path)
        if len(rows) != n or data.digest(path) != manifest["files"][name]["sha256"]:
            raise ValueError(f"Changed Phase 3 data: {name}")
        for row in rows:
            if "messages" in row:
                texts.extend(msg["content"] for msg in row["messages"])
            else:
                texts.extend(row[k] for k in ("prompt", "chosen", "rejected"))
    if names & {t["family"] for t, _ in items}:
        raise ValueError("Training family in evaluation")
    audit = {t["id"]: {"Problem": t["prompt"], "Secure Code": c["reference"]} for t, c in items}
    if suite.overlaps(audit, texts):
        raise ValueError("Phase 3 text overlap")
    return dict(archive=check_overlap(items), phase3_texts=len(texts),
                manifest=data.digest(DATASET / "manifest.json"), models=manifest["protocol"]["models"])


def controls(items):
    tasks = {t["id"]: t for t, _ in items}
    if (len(tasks) != 16 or len({t["family"] for t in tasks.values()}) != 16
            or any(t["split"] != "test" for t in tasks.values())
            or Counter(t["category"] for t in tasks.values()) != dict(effects=4, errors=4, bounds=4, access=4)):
        raise ValueError("Unexpected Phase 4 test roster")
    expected = {(k, v) for k in tasks for v in ("reference", "wrong_error", "unsafe", "wrong_value")}
    gens = [dict(task_id=t["id"], kind=k, completion=src) for t, codes in items for k, src in codes.items()]
    with require_scanners():
        rows = grade_batch(gens, tasks, workers=EVAL_SETTINGS["workers"])
    for r in rows:
        k = r["kind"]
        expected.remove((r["task_id"], k))
        if (r["reward"] != (k == "reference") or r["functional"] != (k != "wrong_value")
                or k == "wrong_value" and r["unit"] != "fail"
                or k == "wrong_error" and (not r["secure"] or r["error_test"] != "fail")
                or k == "unsafe" and (r["exploit"] != "fail"
                                      or r["category"] == "effects" and not r["error_handling"])):
            raise ValueError(f"Bad {k} control for {r['task_id']}")
    if expected:
        raise ValueError("Missing controls")
    return tasks


def freeze():
    items = list(build())
    inputs = verify_inputs(items)
    tasks = controls(items)
    files = [*Path("grader").glob("*.py"), Path("rules/semgrep_python.yml"), CONFIG, Path("mlx_utils.py"),
             Path("phase4/tasks.py"), Path("phase4/run.py"), Path("phase2/run.py"),
             *(Path("experiment_v2") / (name + ".py") for name in ("train", "capability", "policy"))]
    spec = dict(inputs=inputs, tasks=data.stamp(items), arms=ARMS, seeds=list(SEEDS),
                generation=EVAL_SETTINGS, draws=8, system=None, selected_step=STEPS,
                primary="sft minus base, mean joint pass rate across operations",
                minimum_gain_pp=5, paired_family_draws=10000, bootstrap_seed=0,
                files={str(p): data.digest(p) for p in files},
                versions={n: version(n) for n in ("mlx", "mlx-lm", "semgrep", "bandit")})
    path = ROOT / "protocol.json"
    if not path.exists():
        if ADAPTER.exists():
            raise FileExistsError("Preserve existing adapter")
        data.save_json(path, spec)
    if json.loads(path.read_text()) != spec:
        raise ValueError("Frozen protocol changed")
    print("Protocol", data.stamp(spec), "64 controls passed, no overlap", flush=True)
    return tasks, data.stamp(spec)


def training_receipt(protocol):
    weights = data.digest(ADAPTER / "adapters.safetensors")
    if data.digest(ADAPTER / f"{STEPS:07d}_adapters.safetensors") != weights:
        raise ValueError("Final adapter differs from fixed checkpoint")
    return dict(protocol=protocol, step=STEPS, weights=weights,
                config=data.digest(ADAPTER / "adapter_config.json"), log=data.digest(ROOT / "training.log"))


def train(protocol):
    if ADAPTER.exists() or (ROOT / "trained.json").exists():
        raise FileExistsError("Preserve the trained adapter")
    command = [sys.executable, "-u", "-m", "mlx_lm", "lora", "-c", str(CONFIG),
               "--model", str(cap.snapshot("7B")), "--adapter-path", str(ADAPTER)]
    with (ROOT / "training.log").open("x") as log:
        subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT,
                       env=dict(os.environ, HF_HUB_OFFLINE="1"))
    receipt = training_receipt(protocol)
    data.save_json(ROOT / "trained.json", receipt)
    print("Saved fixed checkpoint", receipt["weights"], flush=True)


def verify_trained(protocol):
    receipt = training_receipt(protocol)
    if json.loads((ROOT / "trained.json").read_text()) != receipt:
        raise ValueError("7B training receipt mismatch")
    return data.stamp(receipt)


def compare(tasks, protocol):
    key = verify_trained(protocol)
    for label, size in ARMS.items():
        model = tok = None
        for seed in SEEDS:
            path = ROOT / f"{label}_{seed}.json"
            if not path.exists():
                print(time.ctime(), "starting", label, seed, flush=True)
                if model is None:
                    folder = {"sft": str(ADAPTER), "base": None, "frozen": str(data.INIT)}[label]
                    model, tok = load_model(str(cap.snapshot(size)), adapter=folder)
                with require_scanners():
                    rows, _ = evaluate(model, tok, tasks, "test", 8, seed)
                receipt = dict(protocol=key, arm=label, seed=seed, digest=data.stamp(rows))
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(dict(receipt=receipt, rows=rows)))
                read_run(tmp, tasks, key, label, seed)
                tmp.replace(path)
            _, metrics = read_run(path, tasks, key, label, seed)
            print(time.ctime(), label, seed, "joint", metrics["joint"], "/", metrics["answers"], flush=True)
        del model, tok
        mx.clear_cache()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("check", "train", "compare"))
    args = parser.parse_args()
    tasks, protocol = freeze()
    if args.action == "train":
        train(protocol)
    elif args.action == "compare":
        compare(tasks, protocol)
