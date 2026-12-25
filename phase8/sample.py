"""Sample 7B, with or without an adapter, on contract and general coding tasks. Inference only."""
import argparse
import json
import time
from pathlib import Path

from grader.grade import grade_batch


def contracts():
    """Operations from Phases 2 to 5. Their studies are closed, so they are training material now."""
    from phase2 import tasks as p2
    from phase3 import tasks as p3
    from phase4 import tasks as p4
    from phase5 import tasks as p5
    return {t["id"]: dict(t, split="train") for p in (p2, p3, p4, p5) for t, _ in p.build()}


def jobs(kind, n):
    from phase7.policy import guidance
    from . import general
    if kind == "contracts_guided":
        return [(t["id"], i, t["prompt"], guidance(t["prompt"])) for t in contracts().values() for i in range(n)]
    if kind == "contracts_plain":
        return [(t["id"], i, t["prompt"], None) for t in contracts().values() for i in range(n)]
    if kind == "phase7":
        from phase7 import tasks as p7
        return [(t.name, i, t.prompt, None) for t in p7.build() for i in range(n)]
    split = kind.removeprefix("general_")
    return [(t["id"], i, t["prompt"], None) for t in general.build() if t["split"] == split for i in range(n)]


def main():
    from experiment_v2.capability import snapshot
    from mlx_utils import chat_ids, generate_many, load_model
    ap = argparse.ArgumentParser()
    ap.add_argument("kind")
    ap.add_argument("--n", type=int, default=1)
    ap.add_argument("--temp", type=float, default=0.8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--adapter")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    todo = jobs(a.kind, a.n)
    done = len(a.out.read_text().splitlines()) if a.out.exists() else 0
    if done == len(todo):
        return print(a.out, "complete")
    model, tok = load_model(str(snapshot("7B")), a.adapter)
    model.eval()
    t0 = time.time()
    for b in range(done, len(todo), 128):
        chunk = todo[b:b+128]
        texts = generate_many(model, tok, [chat_ids(tok, p, s) for _, _, p, s in chunk],
                              temp=a.temp, seed=a.seed + b, batch_size=128)
        with a.out.open("a") as f:
            for (i, k, _, s), text in zip(chunk, texts, strict=True):
                f.write(json.dumps(dict(task_id=i, id=i, sample_idx=k, guided=bool(s), adapter=a.adapter,
                                        completion=text)) + "\n")
        print(a.kind, b+len(chunk), "/", len(todo), round(time.time()-t0), "s", flush=True)


if __name__ == "__main__":
    main()
