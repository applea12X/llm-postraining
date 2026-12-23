"""Run one model size on the local suite without a historical training archive."""
import argparse
import json
from pathlib import Path
from statistics import mean

from grader import sandbox, scanners
from . import capability as cap, data
from .tasks import additions, previous


def test_roster():
    rows = [dict(t, origin=origin) for origin, build in (("original", previous), ("new", additions))
            for t, _ in build() if t["split"] == "test"]
    tasks = {t["id"]: t for t in rows}
    if len(rows) != 27 or len(tasks) != 27 or len({t["family"] for t in rows}) != 12:
        raise ValueError("Unexpected local test roster")
    return tasks


def replicate(size, out, adapter=None, check=False):
    if adapter and size != "1.5B":
        raise ValueError("The SFT control requires 1.5B")
    if not sandbox.USE_SANDBOX:
        raise RuntimeError("Local grading requires macOS sandbox-exec")
    if not all(scanners._tool(tool) for tool in ("semgrep", "bandit")) or not Path(scanners.LOCAL_SEMGREP_RULES).is_file():
        raise RuntimeError("Missing local scanners or rules")
    tasks = test_roster()
    model_dir = cap.snapshot(size)
    spec = dict(model=cap.model_id(size), revision=cap.REVISIONS[size], tasks=data.stamp(tasks),
                seeds=[22000 + s for s in cap.SEEDS], samples=cap.TEST_N, generation=cap.EVAL_SETTINGS,
                systems={label: cap.SYSTEMS[prompt] for label, (name, prompt) in cap.ARMS.items()
                         if name == size})
    if adapter:
        spec["local_sft"] = {n: data.digest(adapter / n) for n in ("adapters.safetensors", "adapter_config.json")}
    if check:
        print(json.dumps(spec, indent=2))
        return
    out.mkdir(parents=True, exist_ok=False)
    data.save_json(out / "protocol.json", spec)

    def measure(model, tok, label, system):
        rates = []
        for seed in spec["seeds"]:
            _, scores = cap.evaluate(model, tok, tasks, "test", cap.TEST_N, seed, system=system)
            data.save_json(out / f"{label}_{seed}.json", scores)
            rates.append(scores["macro"])
        print(f"{label} mean joint by family: {mean(rates):.2%}", flush=True)

    model, tok = cap.load_model(str(model_dir))
    for label, system in spec["systems"].items():
        measure(model, tok, label, system)
    del model, tok
    if adapter:
        model, tok = cap.load_model(str(model_dir), adapter=str(adapter))
        measure(model, tok, "local_sft", None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("size", choices=cap.REVISIONS)
    parser.add_argument("--adapter", type=Path, help="Optional 1.5B MLX adapter directory")
    parser.add_argument("--check", action="store_true", help="Check prerequisites without loading a model")
    args = parser.parse_args()
    replicate(args.size, Path("results/replications") / args.size, args.adapter, args.check)
