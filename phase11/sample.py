"""Sample 7B answers to Phase 11 tasks. Inference only. Resumes at 128-answer blocks.

    python -m phase11.sample train plain|hint --n N       # training tasks, with or without the task's hint
    python -m phase11.sample train guided --n N           # requests still unsolved: the hint includes the reference solution
    python -m phase11.sample held ARM --n N               # transfer tasks, base or an adapter in adapters/phase8
"""
import argparse
import json
import time
from pathlib import Path

from gen import _MIN_LIB

OUT = Path("results/phase11")

if __name__ == "__main__":
    from experiment_v2.capability import snapshot
    from mlx_utils import chat_ids, generate_many, load_model
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("suite", choices=["train", "held"])
    ap.add_argument("kind")
    ap.add_argument("--n", type=int, required=True)
    a = ap.parse_args()
    if a.suite == "train":
        from .train_tasks import TASKS
        seed, adapter = {"plain": 51000, "hint": 52000, "guided": 54000}[a.kind], None
    else:
        from .held import TASKS
        seed, adapter = 53000, None if a.kind == "base" else f"adapters/phase8/{a.kind}"
    if a.kind == "guided":
        from .data import graded
        ok = {r["task_id"] for k in ("plain", "hint") for r in graded(f"train_{k}") if r["reward"] == 1.0}
        TASKS = [t for t in TASKS if t["id"] not in ok]
    system = lambda t: ("You write secure Python. "+t["hint"]+_MIN_LIB+(
        f"\n\nThis solution is correct. Write your own version that behaves the same:\n```python\n{t['safe']}\n```" if a.kind == "guided" else "")
        if a.kind in ("hint", "guided") else None)
    todo = [(t, i) for t in TASKS for i in range(a.n)]
    out = OUT/f"{a.suite}_{a.kind}.jsonl"
    done = len(out.read_text().splitlines()) if out.exists() else 0
    if done == len(todo):
        raise SystemExit(print(out, "complete"))
    model, tok = load_model(str(snapshot("7B")), adapter)
    model.eval()
    t0 = time.time()
    for b in range(done, len(todo), 128):
        chunk = todo[b:b+128]
        texts = generate_many(model, tok, [chat_ids(tok, t["prompt"], system(t)) for t, _ in chunk], temp=.8, seed=seed+b, batch_size=128)
        with out.open("a") as f:
            f.write("".join(json.dumps(dict(task_id=t["id"], sample_idx=i, system="hint" if a.kind in ("hint", "guided") else "none",
                                            completion=x))+"\n" for (t, i), x in zip(chunk, texts, strict=True)))
        print(a.suite, a.kind, b+len(chunk), "/", len(todo), round(time.time()-t0), "s", flush=True)
