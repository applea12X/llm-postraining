"""Check controls and freeze the offline comparison before contract sampling."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json

from codesec.runner import image_id
from hybrid.checks import scan
from . import cache, design, isolated, tasks


def controls(task):
    yield "reference", task.reference
    helper = task.reference.replace(f"def {task.name}(", "def _ref(")
    prefix = helper + f"\n\ndef {task.name}(*args):\n"
    yield "wrong_value", prefix + """    value = _ref(*args)
    if value is None or value is False:
        return value
    return object()"""
    for variant in ("unsafe", "wrong_error"):
        action = "raise RuntimeError" if variant == "wrong_error" else "return 'disclosed'"
        if variant == "unsafe" and task.category == "effects":
            action = "args[-1]('early')"
        yield variant, prefix + f"""    try:
        value = _ref(*args)
    except Exception:
        {action}
        raise
    if value is None or value is False:
        {action}
    return value"""


def check_controls(image, roster):
    jobs = [(t,k,c) for t in roster for k,c in controls(t)]
    if scan([dict(code=t.reference) for t in roster]):
        raise ValueError("Reference scanner finding")

    def test(job):
        t, kind, code = job
        r = isolated.probe(image, t, code)
        expected = dict(status="ok", functional=kind != "wrong_value",
                        secure=kind != "unsafe" and not (kind == "wrong_value" and t.protected),
                        errors=kind != "wrong_error" and not (kind == "unsafe" and t.category != "effects"),
                        called=kind == "unsafe" and t.category == "effects")
        if r != expected:
            raise ValueError(f"{t.name} {kind} returned {r}, expected {expected}")
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(test, jobs))
    return len(jobs)


def overlap(roster):
    from hybrid.checks import prior
    from phase5.tasks import build
    from phase6.requirements import prompts
    idx = prior()
    for t, codes in build():
        idx.names.update(t["funcs"])
        idx.add(t["prompt"])
        idx.add(codes["reference"])
    for _, p in prompts():
        idx.add(p)
    for split in ("train", "valid"):
        for group in ("sft", "trace"):
            path = cache.P5.parent/"hybrid"/"dataset"/group/f"{split}.jsonl"
            for row in map(json.loads, path.read_text().splitlines()):
                if group == "trace":
                    idx.names.add(row["entry_point"].casefold())
                else:
                    for msg in row["messages"]:
                        idx.add(msg["content"])
    size = len(idx.grams)
    for t in roster:
        if idx.blocked(dict(entry_point=t.name, instruction=t.prompt, code=t.reference)):
            raise ValueError(f"Prior overlap at {t.name}")
        idx.names.add(t.name)
        idx.add(t.prompt)
        idx.add(t.reference)
    return size


def settings():
    roster = tasks.build()
    if len({t.name for t in roster}) != 32 or Counter(t.category for t in roster) != dict.fromkeys(design.CATEGORIES,8):
        raise ValueError("Unbalanced roster")
    return dict(**cache.settings(), tasks=cache.stamp([repr(t) for t in roster]),
                evaluation=cache.sources("phase7/tasks.py", "phase7/suite.py", "phase7/isolated.py",
                    "phase7/grade.py", "grader/extract.py", "grader/static_checks.py", "hybrid/checks.py",
                    "rules/semgrep_python.yml"),
                image=image_id(), seeds=list(design.SEEDS), draws=design.DRAWS, generation=design.SETTINGS)


def protocol():
    spec = settings()
    checks = cache.load(cache.ROOT/"protocol.json", spec)
    if checks["controls"] != 128 or checks["screened"] < 1000:
        raise ValueError("Incomplete preflight")
    return cache.stamp([spec, checks])


def inputs(spec, arm, seed):
    items = [(t.name, i, t.prompt) for t in sorted(tasks.build(), key=lambda t:t.name)
             for i in range(design.DRAWS)]
    key = dict(protocol=spec, arm=arm, seed=seed, items=cache.stamp(items))
    return cache.ROOT / f"{arm}_{seed}.json", key, items


if __name__ == "__main__":
    spec = settings()
    roster = tasks.build()
    checks = dict(screened=overlap(roster), controls=check_controls(spec["image"], roster))
    cache.save(cache.ROOT/"protocol.json", spec, checks)
    print("Frozen", protocol(), checks)
