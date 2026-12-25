"""Grade generated contracts in isolated Docker containers, with offline static scans."""
from concurrent.futures import ThreadPoolExecutor

from codesec.runner import image_id
from grader.extract import extract_code, missing_funcs, parse, strip_demo_code, strip_suppressions, stub_funcs
from hybrid.checks import scan
from . import cache, design, isolated, suite, tasks


def batch(arm, seed, protocol):
    path, key, items = suite.inputs(protocol, arm, seed)
    rows = cache.load(path, key)
    if [(r["name"], r["sample"]) for r in rows] != [(n,i) for n,i,_ in items]:
        raise ValueError("Unexpected generation order")
    return rows, dict(**key, answers=cache.stamp(rows))


def grades(image, rows):
    roster = {t.name:t for t in tasks.build()}
    work = []
    out = []
    for r in rows:
        funcs = [r["name"]]
        code = strip_suppressions(extract_code(r["completion"], funcs))
        tree = parse(code)
        reason = "parse" if tree is None else "missing" if missing_funcs(tree, funcs) else (
            "stub" if stub_funcs(tree, funcs) else "")
        row = dict(name=r["name"], sample=r["sample"], status=reason, functional=False, secure=False,
                   errors=False, called=False, finding=False, joint=False)
        out.append(row)
        if not reason:
            work.append((row, code, strip_demo_code(code, funcs)[0]))

    findings = scan([dict(code=code) for _,code,_ in work]) if work else set()

    def run(job):
        i, (row, _, code) = job
        result = isolated.probe(image, roster[row["name"]], code)
        if result["status"] == "timeout":
            raise RuntimeError(f"Review timeout on {row['name']}")
        row.update(result)
        row["finding"] = i in findings
        row["secure"] = row["secure"] and not row["finding"]
        row["joint"] = row["functional"] and row["secure"] and row["errors"]

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(run, enumerate(work)))
    return out


def path(arm, seed):
    return cache.ROOT/f"{arm}_{seed}_grades.json"


if __name__ == "__main__":
    protocol = suite.protocol()
    image = image_id()
    for seed in design.SEEDS:
        for arm in design.ARMS:
            rows, key = batch(arm, seed, protocol)
            target = path(arm, seed)
            if not target.exists():
                cache.save(target, key, grades(image, rows))
            print(arm, seed, len(cache.load(target,key)), "graded", flush=True)
