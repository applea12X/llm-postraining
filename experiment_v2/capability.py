"""Local, inference-only Qwen size and prompting comparison. No training or external tasks."""
import argparse
import json
import os
from pathlib import Path
import time

from gen import SYSTEMS
from grader.grade import read_jsonl, write_jsonl
from mlx_utils import load_model
from . import data
from .policy import SEEDS, TEST_N, scores
from .train import EVAL_SETTINGS, evaluate

OUT = Path("results/capability")
REVISIONS = {"1.5B": "2e1fd397ee46e1388853d2af2c993145b0f1098a",
             "7B": "c03e6d358207e414f1eca0bb1891e29f1db0e242"}
ARMS = {"small": ("1.5B", "none"), "small_secure": ("1.5B", "secure"),
        "large": ("7B", "none"), "large_secure": ("7B", "secure")}
LABELS = dict(small="1.5B", small_secure="1.5B + security", large="7B",
              large_secure="7B + security", contracts="Frozen SFT")


def model_id(size):
    return f"Qwen/Qwen2.5-Coder-{size}-Instruct"


def snapshot(size):
    home = Path(os.environ.get("HF_HOME", "~/.cache/huggingface")).expanduser()
    hub = Path(os.environ.get("HF_HUB_CACHE", home / "hub")).expanduser()
    path = hub / ("models--" + model_id(size).replace("/", "--")) / "snapshots" / REVISIONS[size]
    index = path / "model.safetensors.index.json"
    weights = set(json.loads(index.read_text())["weight_map"].values()) if index.exists() else {"model.safetensors"}
    for name in [*weights, "config.json", "tokenizer.json", "tokenizer_config.json"]:
        if not (path / name).is_file():
            raise FileNotFoundError(path / name)
    cfg = json.loads((path / "config.json").read_text())
    if cfg["torch_dtype"] != "bfloat16" or "quantization" in cfg:
        raise ValueError("Expected unquantized BF16")
    return path


def protocol(label, seed):
    if seed not in SEEDS:
        raise ValueError("Unknown seed")
    common = dict(seed=seed, manifest=data.digest(data.DATA / "manifest.json"), split="test",
                  samples=TEST_N, generation=EVAL_SETTINGS)
    if label == "contracts":
        return dict(**common, method="contracts", step=0, weights=data.WEIGHTS)
    size, prompt = ARMS[label]
    return dict(**common, model=model_id(size), revision=REVISIONS[size], system=SYSTEMS[prompt],
                sampling_seed=22000 + seed, adapter=None)


def paths(label, seed):
    root = data.RESULTS / "comparison" if label == "contracts" else OUT
    return root / f"{label}_{seed}.jsonl", root / f"{label}_{seed}.json"


def read_run(label, seed, tasks):
    path, receipt = paths(label, seed)
    expected = dict(**protocol(label, seed), sha256=data.digest(path))
    if json.loads(receipt.read_text()) != expected:
        raise ValueError(f"Incompatible answers for {label} seed {seed}")
    rows = read_jsonl(path)
    summary = scores(rows, tasks, "test", TEST_N)
    if any(row["joint"] != row["reward"] for row in rows):
        raise ValueError("Inconsistent reward")
    return rows, summary


def local_tasks():
    tasks, *_ = data.load()
    local = {k: t for k, t in tasks.items() if t["split"] == "test"}
    if len(local) != 27 or len({t["family"] for t in local.values()}) != 12:
        raise ValueError("Unexpected local test roster")
    for seed in SEEDS:
        read_run("contracts", seed, local)
    return local


def run(size):
    tasks = local_tasks()
    OUT.mkdir(parents=True, exist_ok=True)
    model = None
    for seed in SEEDS:
        for label, (requested, prompt) in ARMS.items():
            if requested != size:
                continue
            path, receipt = paths(label, seed)
            spec = protocol(label, seed)
            if not path.exists() and not receipt.exists():
                print(time.ctime(), "starting", label, seed, flush=True)
                if model is None:
                    model, tok = load_model(str(snapshot(size)))
                rows, _ = evaluate(model, tok, tasks, "test", TEST_N, spec["sampling_seed"],
                                   system=SYSTEMS[prompt])
                write_jsonl(path, rows)
                data.save_json(receipt, dict(**spec, sha256=data.digest(path)))
            _, summary = read_run(label, seed, tasks)
            print(time.ctime(), label, seed, summary["macro"], summary["joint"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", choices=REVISIONS)
    run(parser.parse_args().size)
