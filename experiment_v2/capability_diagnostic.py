"""Secondary sensitivity check on saved answers. Never changes tasks or primary scores."""
from concurrent.futures import ThreadPoolExecutor
import json
from statistics import mean

from grader import sandbox
from grader.extract import extract_code, strip_demo_code, strip_suppressions
from .capability import LABELS, OUT, local_tasks, read_run
from .policy import SEEDS


def omit_true(source):
    """Drop only the generated call and its paired assertion. Retain setup and resets."""
    lines = source.splitlines()
    removed = set()
    for i, line in enumerate(lines):
        if "True" not in line:
            continue
        if line.startswith("assert attempt(lambda: m.") and line.endswith(" is None"):
            removed.add(i)
        elif line.startswith("attempt(lambda: m.") and lines[i+1] in ("assert not calls", "assert not queries"):
            removed.update((i, i+1))
        elif line.startswith("kind, result = res(lambda: m.") and lines[i+1].startswith("assert kind "):
            removed.update((i, i+1))
        else:
            raise ValueError("Unknown fixture shape")
    return "\n".join(line for i, line in enumerate(lines) if i not in removed)


def replay(rows, tasks):
    reduced = {k: [omit_true(t[field]) for field in ("exploit", "error_test")] for k, t in tasks.items()}

    def check(x):
        t = tasks[x["task_id"]]
        if "True" not in t["exploit"] or not x["functional"] or x["static"] or x["bandit"] or x["semgrep"]:
            return int(x["joint"])
        funcs = t["funcs"]
        raw = strip_suppressions(extract_code(x["completion"], funcs))
        code, _ = strip_demo_code(raw, funcs)
        passed = all(sandbox.run_test(code, src)[0] == "pass" for src in reduced[x["task_id"]])
        if x["joint"] and not passed:
            raise ValueError("A full pass failed a reduced check. Inspect nondeterminism.")
        return int(passed)

    with ThreadPoolExecutor(max_workers=8) as pool:
        flags = list(pool.map(check, rows))
    rates = {f: mean(flag for x, flag in zip(rows, flags, strict=True) if tasks[x["task_id"]]["family"] == f)
             for f in sorted({t["family"] for t in tasks.values()})}
    return dict(joint=sum(flags), additional=sum(flags)-int(sum(x["joint"] for x in rows)),
                macro=mean(rates.values()), families=rates)


def run():
    if not sandbox.USE_SANDBOX:
        raise RuntimeError("The diagnostic requires the project sandbox")
    tasks = local_tasks()
    stats = {}
    for label in LABELS:
        rows = [x for seed in SEEDS for x in read_run(label, seed, tasks)[0]]
        stats[label] = replay(rows, tasks)
        print(label, stats[label]["joint"], stats[label]["macro"], flush=True)
    (OUT / "sensitivity.json").write_text(json.dumps(stats, indent=2) + "\n")


if __name__ == "__main__":
    run()
