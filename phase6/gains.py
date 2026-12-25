"""Replay the saved Phase 5 gains and, separately, the frozen-model prompt edits."""
from concurrent.futures import ThreadPoolExecutor
import json

from codesec.runner import image_id
from phase5.plan import SEEDS
from . import controls, edited, replay
from .requirements import CHECKS, EDITS

OUT = replay.TRACE.parent


def revised_jobs():
    from grader.extract import extract_code, missing_funcs, parse, strip_suppressions, stub_funcs

    for arm in edited.ARMS:
        for seed in SEEDS:
            for r in edited.read(arm, seed):
                name = r["name"]
                tree = parse(strip_suppressions(extract_code(r["completion"], [name])))
                row = dict(r, parse_ok=tree is not None,
                           missing_funcs=missing_funcs(tree, [name]) if tree else [name],
                           stub=bool(tree and stub_funcs(tree, [name])))
                yield arm, seed, name, row


def trace(source):
    image = image_id()
    controls.validate(image)
    jobs = list(replay.saved(CHECKS) if source == "saved" else revised_jobs())
    print(source, len(jobs), "answers, both controls passed per operation", flush=True)

    def run(job):
        name = job[2]
        row = replay.replay(image, job, CHECKS, EDITS[name][2], hash_seed=0)
        if name == "normalize_tags" and row["status"] == "tested":
            other = replay.replay(image, job, CHECKS, EDITS[name][2], hash_seed=1)
            if other["status"] != "tested":
                raise ValueError("Incomplete ordering probe")
            row["second"] = other["cases"]
        return row

    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(run, jobs))
    data = dict(image=image, source=source, cases=replay.stamp(repr((CHECKS, EDITS))), rows=rows)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{source}_gains.json").write_text(json.dumps(data, indent=2) + "\n")
    print("Tested", sum(r["status"] == "tested" for r in rows), flush=True)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=("saved", "revised"))
    trace(parser.parse_args().source)
