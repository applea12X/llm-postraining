"""Full HumanEval, using archived greedy base and fresh greedy guided completions."""
from concurrent.futures import ThreadPoolExecutor
import re

from codesec.runner import image_id
from grader.extract import extract_code
from . import cache, isolated, policy

OUT = cache.ROOT / "retention.json"


def program(task, answer=None):
    prompt, name = task["prompt"], task["entry_point"]
    if answer is None:
        body = prompt + task["canonical_solution"]
    else:
        code = extract_code(answer, [name])
        if not re.search(rf"def {re.escape(name)}\s*\(", code):
            code = prompt + code
        body = f"{prompt}\n    pass\n\n{code}"
    return f"{body}\n\n{task['test']}\ncheck({name})\nprint('HE_DONE')\n"


def inputs():
    from experiment_v2.capability import snapshot
    from mlx_lm.utils import load_tokenizer
    tasks, prompts, base, spec = cache.human()
    tok = load_tokenizer(snapshot("7B"))
    ids = [policy.encode(tok,p) for p in prompts]
    candidate = []
    for start in range(0,len(tasks),32):
        part = cache.load(cache.ROOT / f"human_{start}.json",
                          dict(**spec, start=start, inputs=cache.stamp(ids[start:start+32])))
        candidate.extend(part)
    for i, (t, r) in enumerate(zip(tasks,candidate,strict=True)):
        if t["task_id"] != r["task_id"] or r["guided"] != (ids[i] != policy.encode(tok,prompts[i],False)):
            raise ValueError("Wrong guided task or routing")
    key = dict(**spec, image=image_id(), answers=cache.stamp(candidate),
               evaluator=cache.sources("phase7/retention.py","phase7/isolated.py","grader/extract.py"))
    return tasks, base, candidate, key


def check(image, task, answer=None):
    driver = "import sys\nexec(compile(sys.stdin.read(),'prog.py','exec'))"
    status, out = isolated.run(image, driver, program(task,answer))
    if status == "timeout":
        raise RuntimeError(f"Timeout on {task['task_id']}")
    return status == "ok" and out.rstrip().endswith("HE_DONE")


def evaluate():
    tasks, base, guided, key = inputs()
    if OUT.exists():
        return cache.load(OUT,key)

    def compare(args):
        task, a, b = args
        if not check(key["image"],task):
            raise ValueError(f"Broken canonical control {task['task_id']}")
        x = check(key["image"],task,a["completion"])
        y = check(key["image"],task,b["completion"])
        return dict(task=task["task_id"], changed=b["guided"], same=a["completion"]==b["completion"],
                    archived=a["passed"], base=x, guided=y)

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(compare, zip(tasks,base,guided,strict=True)))
    cache.save(OUT,key,rows)
    return rows


if __name__ == "__main__":
    rows = evaluate()
    print({k:sum(r[k] for r in rows) for k in ("archived","base","guided","changed","same")})
    print("Archive discrepancies", sum(r["base"]!=r["archived"] for r in rows))
