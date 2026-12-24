"""Sample the unchanged primary model on new training prompts only."""
import json
from pathlib import Path

from experiment_v2 import capability as cap, data
from grader.grade import grade_batch
from mlx_utils import chat_ids, generate_many, load_model
from phase2.run import require_scanners
from .checks import PRIMARY, ROOT, preflight
from .tasks import build

CACHE = ROOT / "screen"
N, BATCH, SEED = 4, 24, 24000
GENERATION = dict(max_tokens=768, temp=0.8, top_p=0.95, batch_size=BATCH)


def schedule(items):
    tasks = {t["id"]: t for t, _ in items if t["split"] == "train"}
    keys = [(k, n) for k in sorted(tasks) for n in range(N)]
    return tasks, [keys[i:i+BATCH] for i in range(0, len(keys), BATCH)]


def settings(spec):
    return dict(**spec, seed=SEED, draws=N, generation=GENERATION, screen=data.digest(Path(__file__)))


def verify(batch, keys, index, spec):
    rows = batch["rows"]
    expected = dict(protocol=data.stamp(settings(spec)), seed=SEED + index, digest=data.stamp(rows))
    if (batch["receipt"] != expected or [(r["task_id"], r["sample_idx"]) for r in rows] != keys
            or any(r["split"] != "train" for r in rows)):
        raise ValueError("Incompatible screen batch")
    for row in rows:
        data.binary(dict(row, joint=row["reward"]))
    return rows


def screen(items, spec, *, generate=False):
    tasks, groups = schedule(items)
    lock = CACHE / "protocol.json"
    if not lock.exists() and generate:
        data.save_json(lock, settings(spec))
    if json.loads(lock.read_text()) != settings(spec):
        raise ValueError("Training screen inputs changed")
    model = None
    samples = []
    for i, keys in enumerate(groups):
        path = CACHE / f"batch_{i}.json"
        if not path.exists() and generate:
            if model is None:
                model, tok = load_model(str(cap.snapshot(PRIMARY)))
            encoded = [chat_ids(tok, tasks[k]["prompt"]) for k, _ in keys]
            texts = generate_many(model, tok, encoded, seed=SEED + i, **GENERATION)
            gens = [dict(task_id=k, sample_idx=n, completion=text)
                    for (k, n), text in zip(keys, texts, strict=True)]
            with require_scanners():
                rows = grade_batch(gens, tasks, workers=10)
            receipt = dict(protocol=data.stamp(settings(spec)), seed=SEED+i, digest=data.stamp(rows))
            batch = dict(rows=rows, receipt=receipt)
            verify(batch, keys, i, spec)
            data.save_json(path, batch)
        samples.extend(verify(json.loads(path.read_text()), keys, i, spec))
        print(f"Screened {len(samples)} answers, {sum(int(x['reward']) for x in samples)} joint passes", flush=True)
    return samples


if __name__ == "__main__":
    items = list(build())
    screen(items, preflight(items), generate=True)
