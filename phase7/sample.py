"""Offline inference only. Never grade or execute a completion in this process."""
import argparse
import os
from . import cache, design, policy


def sample_human(model, tok):
    from mlx_utils import generate_many
    tasks, prompts, _, spec = cache.human()
    ids = [policy.encode(tok, p) for p in prompts]
    changed = [x != policy.encode(tok, p, False) for x, p in zip(ids, prompts, strict=True)]
    print("HumanEval, changed token sequences", sum(changed), flush=True)
    for start in range(0, len(ids), 32):
        path = cache.ROOT / f"human_{start}.json"
        key = dict(**spec, start=start, inputs=cache.stamp(ids[start:start+32]))
        if not path.exists():
            answers = generate_many(model, tok, ids[start:start+32], **spec["generation"])
            rows = [dict(task_id=t["task_id"], guided=changed[i], completion=text)
                    for i, (t, text) in enumerate(zip(tasks[start:start+32], answers, strict=True), start)]
            cache.save(path, key, rows)
        print(path, len(cache.load(path, key)), flush=True)


def sample_contracts(model, tok):
    from mlx_utils import generate_many
    from .suite import inputs, protocol
    spec = protocol()
    for seed in design.SEEDS:
        for arm in design.ARMS:
            path, key, items = inputs(spec, arm, seed)
            if not path.exists():
                ids = [policy.encode(tok, prompt, arm == "guided") for _, _, prompt in items]
                texts = generate_many(model, tok, ids, seed=seed, **design.SETTINGS)
                rows = [dict(name=name, sample=i, completion=text)
                        for (name, i, _), text in zip(items, texts, strict=True)]
                cache.save(path, key, rows)
            print(path, len(cache.load(path, key)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("human", "contracts"))
    args = parser.parse_args()
    if os.getenv("HF_HUB_OFFLINE") != "1":
        raise RuntimeError("Use HF_HUB_OFFLINE=1")
    from experiment_v2.capability import snapshot
    from mlx_utils import load_model
    base = snapshot("7B")
    if base.name != cache.BASE:
        raise ValueError("Wrong model revision")
    model, tok = load_model(str(base))
    model.eval()
    (sample_human if args.study == "human" else sample_contracts)(model, tok)
