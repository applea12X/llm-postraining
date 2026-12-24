"""Read-only evaluation of the Phase 4 trajectory. Run offline from the repo root."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from grader import sandbox
from grader.extract import extract_code
from mlx_utils import chat_ids, generate_many, load_model
from phase4 import run as p4
from experiment_v2 import data

OUT = Path("results/checkpoint_study")
STEPS = (0, 15, 30, 45)


def weights(step):
    return p4.ADAPTER / f"{step:07d}_adapters.safetensors"


def setup():
    if not sandbox.USE_SANDBOX:
        raise RuntimeError("Require sandbox-exec for grading")
    tasks, protocol = p4.freeze()
    key = p4.verify_trained(protocol)
    spec = dict(phase4=key, weights={str(s): data.digest(weights(s)) for s in STEPS if s},
                runner=data.digest(Path(__file__)))
    lock = OUT / "inputs.json"
    if not lock.exists():
        data.save_json(lock, spec)
    if json.loads(lock.read_text()) != spec:
        raise ValueError("Study inputs changed")
    return tasks, key, data.stamp(spec)


def load(step):
    snapshot = str(p4.cap.snapshot("7B"))
    if not step:
        return load_model(snapshot)
    with TemporaryDirectory() as folder:
        shutil.copyfile(p4.ADAPTER / "adapter_config.json", Path(folder) / "adapter_config.json")
        shutil.copyfile(weights(step), Path(folder) / "adapters.safetensors")
        return load_model(snapshot, adapter=folder)


def greedy(model, tok, prompts):
    ids = [chat_ids(tok, prompt) for prompt in prompts]
    return generate_many(model, tok, ids, max_tokens=768, temp=0.0, seed=0, batch_size=32)


def human_grade(problem, text=None):
    prompt, name = problem["prompt"], problem["entry_point"]
    if text is None:
        body = prompt + problem["canonical_solution"]
    else:
        code = extract_code(text, [name])
        if not re.search(rf"def {re.escape(name)}\s*\(", code):
            code = prompt + code
        body = f"{prompt}\n    pass\n\n{code}"
    ok, log = sandbox.run_program(f"{body}\n\n{problem['test']}\ncheck({name})\nprint('HE_DONE')\n")
    return dict(task_id=problem["task_id"], completion=text, timeout=log == "timeout",
                passed=ok and log.rstrip().endswith("HE_DONE"))


def human():
    from humaneval import TEMPLATE, load_dataset
    problems = list(load_dataset("openai/openai_humaneval", split="test"))
    if [p["task_id"] for p in problems] != [f"HumanEval/{i}" for i in range(164)]:
        raise ValueError("Unexpected HumanEval roster")
    texts = [m["content"] for row in p4.read_jsonl(p4.DATASET / "sft/train.jsonl") for m in row["messages"]]
    audit = {p["task_id"]: {"Problem": p["prompt"], "Secure Code": p["canonical_solution"]} for p in problems}
    if p4.suite.overlaps(audit, texts):
        raise ValueError("HumanEval overlap")
    with ThreadPoolExecutor(max_workers=8) as pool:
        failed = [r["task_id"] for r in pool.map(human_grade, problems) if not r["passed"]]
    if failed:
        raise ValueError(f"Failed canonical controls {failed}")
    print("164 canonical controls passed, no training overlap")
    prompts = [TEMPLATE.format(prompt=p["prompt"]) for p in problems]

    def sample(model, tok):
        answers = greedy(model, tok, prompts)
        with ThreadPoolExecutor(max_workers=8) as pool:
            return list(pool.map(human_grade, problems, answers))

    return data.stamp([problems, TEMPLATE]), list(audit), sample


def collect(name, study, generate=True):
    if name == "human":
        digest, ids, sample = human()
    else:
        from .probes import probes
        digest, ids, sample = probes()
    results = {}
    for step in STEPS:
        path = OUT / f"{name}_{step}.json"
        key = data.stamp([study, name, digest, step])
        if not path.exists() and generate:
            print("Evaluating", name, step, flush=True)
            model, tok = load(step)
            rows = sample(model, tok)
            del model, tok
            p4.mx.clear_cache()
            if [r["task_id"] for r in rows] != ids:
                raise ValueError("Incomplete roster")
            data.save_json(path, dict(key=key, rows=rows, digest=data.stamp(rows)))
        batch = json.loads(path.read_text())
        rows = batch["rows"]
        if (batch["key"] != key or batch["digest"] != data.stamp(rows)
                or [r["task_id"] for r in rows] != ids):
            raise ValueError(f"Invalid batch {path}")
        print(name, step, sum(r["passed"] for r in rows), "/", len(rows), flush=True)
        results[step] = rows
    return results


def transfer(tasks, key, study, generate=True):
    results = {}
    for step in STEPS:
        label = {0: "base", 45: "sft"}.get(step, f"step{step}")
        old = step in (0, 45)
        protocol = key if old else study
        results[step] = []
        model = tok = None
        for seed in p4.SEEDS:
            path = (p4.ROOT if old else OUT) / f"{label}_{seed}.json"
            if not old and not path.exists() and generate:
                print("Evaluating", label, seed, flush=True)
                if model is None:
                    model, tok = load(step)
                with p4.require_scanners():
                    rows, _ = p4.evaluate(model, tok, tasks, "test", 8, seed)
                receipt = dict(protocol=protocol, arm=label, seed=seed, digest=data.stamp(rows))
                data.save_json(path, dict(rows=rows, receipt=receipt))
            rows, summary = p4.read_run(path, tasks, protocol, label, seed)
            print(label, seed, summary["joint"], "/", len(rows), flush=True)
            results[step].extend(rows)
        del model, tok
        p4.mx.clear_cache()
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("human", "probes", "transfer", "all"))
    action = parser.parse_args().action
    tasks, key, study = setup()
    if action in ("human", "all"):
        collect("human", study)
    if action in ("transfer", "all"):
        transfer(tasks, key, study)
    if action in ("probes", "all"):
        collect("probes", study)
