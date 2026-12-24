"""Post-hoc sensitivity check. Rename only the function in each boundary pair."""
from pathlib import Path
import re

from .probes import build


def renamed():
    names = {}
    for t, code in build():
        if t["category"] != "bounds" or not (t["id"].endswith("_raise") or t["variant"] == "boundary"):
            continue
        name = t["family"]
        alias = names.setdefault(name, f"compute_{len(names)+1}")
        def change(text):
            return re.sub(rf"\b{name}\b", alias, text)
        task = dict(t, funcs=[alias])
        for field in ("prompt", "unit", "exploit", "error_test"):
            task[field] = change(t[field])
        yield task, change(code)


def collect(study, generate=True):
    from .run import OUT, STEPS, data, p4, greedy, load
    import json
    items = list(renamed())
    tasks = {t["id"]: t for t, _ in items}
    refs = dict((t["id"], code) for t, code in items)
    pairs = [(t["original"], t["id"]) for t, _ in items if "original" in t]
    if len(tasks) != 16 or len(pairs) != 8:
        raise ValueError("Invalid renamed roster")

    def grade(answers):
        samples = [dict(task_id=k, completion=v) for k, v in answers.items()]
        samples.extend(dict(task_id=a, completion=answers[b]) for a, b in pairs)
        samples.extend(dict(task_id=b, completion=answers[a]) for a, b in pairs)
        with p4.require_scanners():
            rows = p4.grade_batch(samples, tasks, workers=10)
        if any(r[k] == "timeout" for r in rows for k in ("unit", "exploit", "error_test")):
            raise ValueError("Timeout in rename probe")
        return [int(r["reward"]) for r in rows]

    if grade(refs) != [1]*16 + [0]*16:
        raise ValueError("Broken renamed controls")
    results = {}
    for step in STEPS:
        key = data.stamp([study, step, items, data.digest(Path(__file__))])
        path = OUT / f"rename_{step}.json"
        if not path.exists() and generate:
            model, tok = load(step)
            texts = greedy(model, tok, [t["prompt"] for t, _ in items])
            del model, tok
            p4.mx.clear_cache()
            answers = dict(zip(tasks, texts, strict=True))
            scores = grade(answers)
            data.save_json(path, dict(key=key, answers=answers, scores=scores,
                                      digest=data.stamp([answers, scores])))
        batch = json.loads(path.read_text())
        scores = batch["scores"]
        if (batch["key"] != key or batch["digest"] != data.stamp([batch["answers"], scores])
                or batch["answers"].keys() != tasks.keys() or len(scores) != 32):
            raise ValueError("Changed rename batch")
        passes = dict(zip(tasks, scores[:16], strict=True))
        results[str(step)] = {tasks[a]["family"]: dict(original=passes[a], changed=passes[b], old=scores[16+i])
                              for i, (a, b) in enumerate(pairs)}
        print("Renamed", step, sum(scores[:16]), "of 16, old", sum(scores[16:24]), flush=True)
    return results


if __name__ == "__main__":
    from .run import setup
    collect(setup()[2])
