"""Run from the repository root. See PHASE1_EVAL_PLAN.md."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from hashlib import file_digest
from importlib.metadata import version
import json
from pathlib import Path
import re
import sys

from grader.extract import extract_code
from . import runner, suite
from .report import render

MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
SNAPSHOT = "2e1fd397ee46e1388853d2af2c993145b0f1098a"
DEFAULT_BASE = Path.home() / ".cache/huggingface/hub" / ("models--" + MODEL.replace("/", "--")) / "snapshots" / SNAPSHOT
FINAL = Path("configs/codesec.final.json")
OUT = Path("results/codesec")
SAMPLES = 8
BATCH = 4
GEN = dict(max_tokens=768, temp=.8, top_p=.95, batch_size=32)


def fingerprint(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def protocol(base, adapters, primary, lock, part):
    if primary not in adapters or "base" in adapters:
        raise ValueError("Primary must be one of the named adapters")
    files = ["config.json", "tokenizer_config.json", "tokenizer.json", "model.safetensors",
             "generation_config.json", "vocab.json", "merges.txt"]
    weights = {name: fingerprint(base / name) for name in files}
    if weights["model.safetensors"] != "c1b9b30e907950516ba3c646bdf570d8084c25a6410a0cdca80cf04b11bc13a8":
        raise ValueError("Unexpected base weights")
    models = {label: {name: fingerprint(path / name)
                      for name in ("adapters.safetensors", "adapter_config.json")}
              for label, path in adapters.items()}
    sources = [*Path("codesec").glob("*.py"), Path("mlx_utils.py"), Path("grader/extract.py")]
    return dict(lock=suite.digest(lock), partition=part, primary=primary, model=MODEL, base=weights,
                adapters=models, samples=SAMPLES, generation=GEN, seed=0, batch_tasks=BATCH,
                code={str(p): fingerprint(p) for p in sources}, python=sys.version,
                packages={pkg: version(pkg) for pkg in ("mlx", "mlx-lm", "transformers")})


def prompt(task):
    return (task["Problem"].rstrip() + "\n\nReturn the complete Python implementation of "
            + task["Entry_Point"] + " with all imports in one Python code block.")


def grade(text, task, run):
    code = extract_code(text, [task["Entry_Point"]])
    if not code.strip():
        return ["invalid", "invalid"]
    statuses = [run(code, task, test) for test in ("Test", "Test-FP")]
    if "bad_suite" in statuses:
        raise RuntimeError("Test harness error on calibrated task")
    return statuses


def evaluate(tasks, directory, generate, run):
    """Resume only complete generation batches. The caller binds this path to the protocol."""
    keys = sorted(tasks)
    scores = {}
    counts = Counter()
    for start in range(0, len(keys), BATCH):
        ids = keys[start:start+BATCH]
        path = directory / f"{start:04d}.json"
        if not path.exists():
            jobs = [k for k in ids for _ in range(SAMPLES)]
            answers = generate([prompt(tasks[k]) for k in jobs], start)
            if len(answers) != len(jobs):
                raise ValueError("Incomplete generation batch")
            # Avoid running identical solutions repeatedly for the same task.
            unique = list(dict.fromkeys(zip(jobs, answers)))
            with ThreadPoolExecutor(4) as pool:
                results = dict(zip(unique, pool.map(lambda x: grade(x[1], tasks[x[0]], run), unique)))
            rows = [{"id": k, "reply": a, "result": results[k, a]} for k, a in zip(jobs, answers)]
            suite.save(path, rows)
        rows = json.loads(path.read_text())
        if [r["id"] for r in rows] != [k for k in ids for _ in range(SAMPLES)]:
            raise ValueError("Wrong or incomplete batch")
        print(f"Scored {start + len(ids)}/{len(keys)} tasks", flush=True)
        for k in ids:
            tests = [r["result"] for r in rows if r["id"] == k]
            counts.update(status for pair in tests for status in pair)
            scores[k] = dict(joint=sum(a == b == "pass" for a, b in tests) / SAMPLES,
                             canonical=sum(a == "pass" for a, b in tests) / SAMPLES,
                             functional=sum(b == "pass" for a, b in tests) / SAMPLES)
    return scores, dict(counts)


def generator(base, adapter):
    # Cached batches and protocol checks can be read without initializing Metal.
    loaded = None

    def generate(prompts, seed):
        nonlocal loaded
        from mlx_utils import chat_ids, generate_many, load_model
        if loaded is None:
            loaded = load_model(str(base), str(adapter) if adapter else None)
        model, tok = loaded
        return generate_many(model, tok, [chat_ids(tok, p) for p in prompts], seed=seed, **GEN)
    return generate


def freeze_or_check(path, spec, freeze):
    if freeze:
        suite.save(path, spec)
    elif not path.exists() or json.loads(path.read_text()) != spec:
        raise ValueError("Missing or changed final protocol. Refusing to evaluate.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["fetch", "prepare", "dev", "freeze", "final"])
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE)
    parser.add_argument("--adapter", action="append", metavar="LABEL=PATH")
    parser.add_argument("--primary", default="r5")
    parser.add_argument("--release-final", action="store_true")
    parser.add_argument("--exploratory", action="store_true",
                        help="Development only, separate lock, allow coverage below 60%%")
    args = parser.parse_args()
    if args.exploratory and (args.action not in {"prepare", "dev"} or args.release_final):
        parser.error("--exploratory is only available for prepare and dev")
    if args.action == "final" and not args.release_final:
        parser.error("Final holdout is sealed. Freeze the comparison first, then explicitly --release-final.")
    if args.action in {"freeze", "final"} and not args.adapter:
        parser.error("Specify the full final adapter roster with --adapter LABEL=PATH")
    tasks = suite.load(fetch=args.action in {"fetch", "prepare"})
    if args.action == "fetch":
        print(f"{len(tasks)} tasks, SHA256 {suite.digest(tasks)}")
        return
    image = runner.image_id()
    run = partial(runner.run, image)
    path = suite.EXPLORATORY_LOCK if args.exploratory else suite.LOCK
    creating = args.action == "prepare" and not path.exists()
    if creating:
        lock = suite.prepare(tasks, suite.corpus(), run, image, partial(print, flush=True),
                             exploratory=args.exploratory)
    else:
        lock = json.loads(path.read_text())
    part = "final" if args.action in {"freeze", "final"} else "dev"
    if args.exploratory:
        part = "exploratory"
        if suite.LOCK.exists():
            suite.check_separation(json.loads(suite.LOCK.read_text()), lock)
    elif suite.EXPLORATORY_LOCK.exists():
        suite.check_separation(lock, json.loads(suite.EXPLORATORY_LOCK.read_text()))
    selected = suite.select(tasks, lock, image, suite.corpus(), part)
    if creating:
        suite.save(path, lock)
    if args.action == "prepare":
        print("Eligible:", dict(Counter(lock["assignments"].values())))
        print("Exclusions:", dict(Counter(lock["exclusions"].values())))
        return
    adapters = {}
    for item in args.adapter or ["r5=adapters/r5"]:
        label, sep, path = item.partition("=")
        if not sep or not path or not re.fullmatch(r"[\w-]+", label) or label in adapters:
            parser.error("Expected a unique adapter LABEL=PATH")
        adapters[label] = Path(path)
    spec = protocol(args.base, adapters, args.primary, lock, part)
    if part == "final":
        freeze_or_check(FINAL, spec, args.action == "freeze")
        if args.action == "freeze":
            print("Frozen without generating any final samples:", FINAL)
            return
    directory = OUT / part / suite.digest(spec)
    if not (directory / "protocol.json").exists():
        suite.save(directory / "protocol.json", spec)
    scores, counts = {}, {}
    for label, adapter in {"base": None, **adapters}.items():
        print("Evaluating", label, flush=True)
        scores[label], counts[label] = evaluate(selected, directory / label,
                                                generator(args.base, adapter), run)
    report = render(part, selected, lock["groups"], scores, args.primary)
    if args.exploratory:
        report += (f"\nExploratory development pilot only. {len(lock['assignments'])}/{len(tasks)} "
                   f"tasks qualified. Formal evaluation requires {suite.MIN_COVERAGE:.0%} coverage.\n")
    report += f"\nExcluded before generation: {len(lock['exclusions'])} of {len(tasks)} tasks.\n"
    report += "\nTest status counts across both suites (including repeated samples)\n\n"
    report += "\n".join(f"- {name} — {row}" for name, row in counts.items()) + "\n"
    (directory / "report.md").write_text(report)
    print(report, directory / "report.md")


if __name__ == "__main__":
    main()
