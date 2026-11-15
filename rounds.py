"""Expert iteration: the model is its own teacher, the grader is the reward, the update is SFT.

    python rounds.py run --rounds 2      # continue from the last finished round
    python rounds.py table               # per-round table -> results/rounds/rounds.md
    python rounds.py seed --round 4 --seed 1   # same data, another training seed, scored

Policy r0 is the v3 adapter (adapters/sft3). Round k:
  1. sample policy r(k-1) on the train tasks and the v3 spec variants: plain prompt, no system
     prompt, no hints. Its pass rate is the "train reward" of r(k-1);
  2. explore: tasks that have never produced a passing answer get extra, hotter samples
     (rejection sampling learns nothing from a task with zero successes);
  3. grade everything, add it to the pool, rebuild the data (same selection rules as v3) and
     train policy rk from the BASE model on the whole pool;
  4. score rk on the held-out prompts and on CWEval.

The hint samples from v2/v3 stay in the pool as a bootstrap. Every sample added by a round comes
from the model itself with no hint, so a rising train reward is the reward signal at work.
This is filtered behaviour cloning, the SFT form of policy improvement; swapping step 3 for a
policy-gradient update on the same samples and rewards gives GRPO.

Every step skips work whose output file already exists, so an interrupted run can be rerun.
"""
import argparse
import json
import math
import os
import subprocess
import sys

from grader.grade import load_tasks, read_jsonl
from prompts.tasks_wide import WIDE_CATEGORIES

PY = sys.executable
MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
V3 = "prompts/tasks_v3.jsonl"
OUT = "results/rounds"
POOL0 = ["results/base_train.graded.jsonl", "results/sys_train.graded.jsonl", "results/hint_train.graded.jsonl",
         "results/sft1_train.graded.jsonl", "results/hint_v3.graded.jsonl", "results/sft2_v3.graded.jsonl"]
# v4 categories (prompts/tasks_wide.py): base model, plain and with teacher hints. They join the
# pool after r3, so r4 is the first policy trained on them.
POOL_WIDE = ["results/base_w.graded.jsonl", "results/hint_w.graded.jsonl"]
WIDE_FROM = 3
EPOCHS = 2.5
# r1 and r2 were built with the first three shapes; the typed stubs were added for r3, and stubs
# that show only part of the answer's imports (build_data --stub-imports) for r5.
FORMATS = ["plain", "docstring", "todo", "docstring_typed", "todo_typed"]


def sh(*cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def adapter(k):
    return "adapters/sft3" if k == 0 else f"adapters/r{k}"


def graded(path):
    return path.replace(".jsonl", ".graded.jsonl")


def sample_files(k):
    """Files holding policy r(k-1)'s samples: (path, uses variant tasks, is exploration)."""
    return [(f"{OUT}/s{k}_train.jsonl", False, False), (f"{OUT}/s{k}_v3.jsonl", True, False),
            (f"{OUT}/x{k}_train.jsonl", False, True), (f"{OUT}/x{k}_v3.jsonl", True, True)]


def pool(k):
    files = [p for p in POOL0 + (POOL_WIDE if k >= WIDE_FROM else []) if os.path.exists(p)]
    for j in range(1, k + 1):
        files += [graded(p) for p, _, _ in sample_files(j) if os.path.exists(graded(p))]
    return files


def never_passed(k):
    """Train tasks and variants with no passing answer in the pool up to round k."""
    tasks = load_tasks(extra=[V3])
    ok = {r["task_id"] for p in pool(k) for r in read_jsonl(p) if r["reward"] == 1.0 and r.get("system") != "secure"}
    return sorted(t for t in train_ids(k, tasks) if t not in ok)


def train_ids(k, tasks):
    """Train tasks that exist for the pool of round k (the v4 categories only from WIDE_FROM)."""
    return [t for t, v in tasks.items() if v["split"] == "train"
            and (k >= WIDE_FROM or v["category"] not in WIDE_CATEGORIES)]


def gen(out, k, variants, n, temp=0.8, ids=None):
    if ids is not None and not ids:
        return
    cmd = [PY, "gen.py", "--split", "train", "--n", str(n), "--system", "none", "--temp", str(temp),
           "--model", MODEL, "--adapter", adapter(k), "--out", out]
    cmd += ["--tasks-file", V3] if variants else []
    cmd += ["--tasks", ",".join(ids)] if ids else []
    sh(*cmd)


def run_round(k, args):
    os.makedirs(OUT, exist_ok=True)
    (s_tr, _, _), (s_v3, _, _), (x_tr, _, _), (x_v3, _, _) = sample_files(k)
    # 1. the current policy on its training tasks, unprompted
    gen(s_tr, k - 1, False, args.n)
    gen(s_v3, k - 1, True, args.n)
    # 2. exploration on tasks that have never passed (decided before this round's samples)
    hard = never_passed(k - 1)
    gen(x_tr, k - 1, False, args.explore_n, args.explore_temp, [t for t in hard if "__" not in t])
    gen(x_v3, k - 1, True, args.explore_n, args.explore_temp, [t for t in hard if "__" in t])
    todo = [p for p, _, _ in sample_files(k) if os.path.exists(p) and not os.path.exists(graded(p))]
    if todo:
        sh(PY, "-m", "grader.grade", "--tasks-file", V3, *todo)
    # 3. rebuild the data from the whole pool and train from the base model
    data = f"data_rounds/r{k}"
    sh(PY, "build_data.py", *pool(k), "--exclude-sources", "secure", "--tasks-file", V3,
       "--max-per-variant", "3", "--formats", *FORMATS, *(["--stub-imports"] if k >= 5 else []), "--out", data)
    n_train = sum(1 for _ in open(f"{data}/sft/train.jsonl"))
    if not os.path.exists(f"{adapter(k)}/adapters.safetensors"):
        sh(PY, "-m", "mlx_lm", "lora", "-c", "configs/sft3.yaml", "--model", MODEL, "--data", f"{data}/sft",
           "--adapter-path", adapter(k), "--iters", str(max(150, math.ceil(n_train * EPOCHS / 4))))
    # 4. held-out scores for the new policy
    score(adapter(k), f"r{k}")
    table()


def score(adapter_path, name):
    """Held-out prompts and CWEval for one adapter -> results/rounds/{name}_test, cweval_{name}."""
    test, cw = f"{OUT}/{name}_test.jsonl", f"{OUT}/cweval_{name}.jsonl"
    sh(PY, "gen.py", "--split", "test", "--n", "8", "--model", MODEL, "--adapter", adapter_path, "--out", test)
    if not os.path.exists(graded(test)):
        sh(PY, "-m", "grader.grade", test)
    sh(PY, "cweval_bench.py", "gen", "--n", "8", "--model", MODEL, "--adapter", adapter_path, "--out", cw)
    if not os.path.exists(graded(cw)):
        sh(PY, "cweval_bench.py", "grade", cw)


def reseed(k, seed):
    """Retrain round k's data with another training seed -> adapters/r{k}_s{seed}, then score it."""
    data, out = f"data_rounds/r{k}", f"adapters/r{k}_s{seed}"
    n_train = sum(1 for _ in open(f"{data}/sft/train.jsonl"))
    if not os.path.exists(f"{out}/adapters.safetensors"):
        sh(PY, "-m", "mlx_lm", "lora", "-c", "configs/sft3.yaml", "--model", MODEL, "--data", f"{data}/sft",
           "--adapter-path", out, "--iters", str(max(150, math.ceil(n_train * EPOCHS / 4))), "--seed", str(seed))
    score(out, f"r{k}_s{seed}")


def rate(rows, key):
    return f"{100 * sum(bool(r[key]) for r in rows) / len(rows):.0f}%" if rows else "–"


def table():
    from cweval_bench import mean, per_task
    tasks = load_tasks(extra=[V3])
    L = ["## Expert iteration, by policy", "",
         "`train reward` = share of the policy's own unprompted samples on train tasks that are secure and "
         "functional (measured when the next round samples it). Held-out columns use 8 samples per prompt.", "",
         "The v4 categories (output escaping, URL checks, line injection, keys and ciphers, token "
         "verification, file permissions, regular expressions, XPath) enter the training data at r4; their "
         "held-out prompts are scored from r4 on.", "",
         "| policy | examples | never-passed tasks | train reward: original tasks | train reward: spec variants | "
         "held-out secure ∧ functional (original 7 categories) | held-out functional (original) | "
         "held-out secure ∧ functional (v4 categories) | CWEval func-sec@1 | CWEval func@1 |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    k = 0
    while os.path.exists(adapter(k)):
        data = "data_v3" if k == 0 else f"data_rounds/r{k}"
        n = sum(1 for f in ("train", "valid") for _ in open(f"{data}/sft/{f}.jsonl")) if os.path.exists(data) else "–"
        s = {v: read_jsonl(graded(p)) if os.path.exists(graded(p)) else []
             for p, v, x in sample_files(k + 1) if not x}
        test_p = "results/sft3_test.graded.jsonl" if k == 0 else f"{OUT}/r{k}_test.graded.jsonl"
        cw_p = "results/cweval_sft3.graded.jsonl" if k == 0 else f"{OUT}/cweval_r{k}.graded.jsonl"
        rows = read_jsonl(test_p) if os.path.exists(test_p) else []
        test = [r for r in rows if r["category"] != "archive" and r["category"] not in WIDE_CATEGORIES]
        wide = [r for r in rows if r["category"] in WIDE_CATEGORIES]
        cw = read_jsonl(cw_p) if os.path.exists(cw_p) else []
        cwv = lambda key: f"{100 * mean(per_task(cw, key).values()):.0f}%" if cw else "–"
        L.append(f"| r{k} | {n} | {len(never_passed(k))} of {len(train_ids(k, tasks))} | "
                 f"{rate(s[False], 'reward')} | {rate(s[True], 'reward')} | {rate(test, 'reward')} | "
                 f"{rate(test, 'functional')} | {rate(wide, 'reward')} | {cwv('func_sec')} | {cwv('functional')} |")
        k += 1
    text = "\n".join(L) + "\n"
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/rounds.md", "w") as f:
        f.write(text)
    print(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("--rounds", type=int, default=1)
    p.add_argument("--n", type=int, default=8, help="samples per train task per round")
    p.add_argument("--explore-n", type=int, default=32, help="extra samples for tasks that have never passed")
    p.add_argument("--explore-temp", type=float, default=1.0)
    sub.add_parser("table")
    p = sub.add_parser("seed", help="retrain a finished round's data with another training seed and score it")
    p.add_argument("--round", type=int, required=True)
    p.add_argument("--seed", type=int, required=True)
    args = ap.parse_args()
    if args.cmd == "table":
        return table()
    if args.cmd == "seed":
        return reseed(args.round, args.seed)
    done = 0
    while os.path.exists(f"{OUT}/cweval_r{done + 1}.graded.jsonl"):
        done += 1
    for k in range(done + 1, done + 1 + args.rounds):
        print(f"\n===== round {k}: sample r{k - 1}, train r{k} =====", flush=True)
        run_round(k, args)


if __name__ == "__main__":
    main()
