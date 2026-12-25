"""Ordinary coding tasks with tests, for self-distillation and for retention checks.

Source: the pinned OpenCodeInstruct subset already on disk. Tasks near HumanEval, any earlier
suite or the fresh Phase 8 tasks are dropped, and the three splits share no near duplicates.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path

from grader.extract import extract_code
from hybrid import audit, checks
from . import design

PATH = Path("results/phase8/general.json")


def build():
    if PATH.exists():
        return json.loads(PATH.read_text())
    from cweval_bench import TASKS, code_prompt
    from phase5 import tasks as p5
    from phase7 import tasks as p7
    from . import tasks as p8
    idx = checks.prior()
    for t, codes in p5.build():
        idx.names.update(t["funcs"]); idx.add(t["prompt"]); idx.add(codes["reference"])
    for t in p7.build():
        idx.names.add(t.name); idx.add(t.prompt); idx.add(t.reference)
    for t in p8.TASKS:
        idx.names.update(t["funcs"]); idx.add(t["prompt"]); idx.add(t["safe"])
    for t in TASKS:
        idx.add(code_prompt(t))
    pool = [r for r in audit.load()["clean"] if checks.public_task(r)]
    pool.sort(key=lambda r: sha256(("p8" + r["id"]).encode()).hexdigest())
    want = [s for s, n in (("final", design.GENERAL["final"]), ("dev", design.GENERAL["dev"]),
                           ("train", design.GENERAL["train"])) for _ in range(n)]
    out = []
    for r in pool:
        if len(out) == len(want):
            break
        if len(r["instruction"]) > 2500 or idx.blocked(r):
            continue
        idx.names.add(r["entry_point"].casefold()); idx.add(r["instruction"]); idx.add(r["code"])
        out.append(dict(id="gen_" + r["id"][:12], split=want[len(out)], func=r["entry_point"],
                        prompt=r["instruction"].strip() + f"\n\nName the function `{r['entry_point']}`.",
                        tests="\n".join(json.loads(r["testcase"])), code=r["code"]))
    PATH.write_text(json.dumps(out))
    return out


def grade(rows, tasks=None):
    """rows: dicts with id and completion. Each runs in its own disposable container."""
    tasks = tasks or {t["id"]: t for t in build()}
    image = checks.image_id()

    def one(r):
        t = tasks[r["id"]]
        return checks.run(image, extract_code(r["completion"], [t["func"]]) + "\n\n" + t["tests"] + "\nprint('CHECKED')\n")
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(one, rows))


if __name__ == "__main__":
    from collections import Counter
    items = build()
    ok = grade([dict(id=t["id"], completion=f"```python\n{t['code']}\n```") for t in items])
    print(Counter(t["split"] for t in items), "references passing", Counter((t["split"], o) for t, o in zip(items, ok)))
    bad = {t["id"] for t, o in zip(items, ok) if not o}
    PATH.write_text(json.dumps([t for t in items if t["id"] not in bad]))
