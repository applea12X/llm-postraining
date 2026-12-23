"""Read-only preflight over prepared rows, control grades and logged samples."""
from collections import Counter
import random

from grader.grade import read_jsonl
from rl_train import advantages
from . import data
from .policy import BATCH, GROUP, GROUPS, SEEDS, STEPS, balanced, mixed_pool


def check():
    tasks, sft, pairs, routes = data.load()
    controls = read_jsonl(data.DATA / "controls.jsonl")
    data.check_controls([*data.additions(), *data.previous()], controls)
    if any(not t["unit"] or not t["exploit"] for t in tasks.values()):
        raise ValueError("Missing required test")
    if data.digest(data.OLD_LOG) != data.OLD_HASH:
        raise ValueError("Archived sample file changed")
    pool = mixed_pool(tasks, routes)
    print("Prompt splits", dict(Counter(t["split"] for t in tasks.values())))
    print("Verified controls", len(controls))
    print("Training disposition", dict(Counter(routes.values())))
    print("Continued SFT examples", len(sft))
    print("Preference pairs", dict(Counter(x["reason"] for x in pairs)))
    print("Mixed contract families", data.coverage(tasks, routes))
    for seed in SEEDS:
        for rows, field, size in [(sft, "category", BATCH), (pairs, "reason", BATCH), (pool, "lane", GROUPS)]:
            rng, counts, assigned = random.Random(seed), Counter(), Counter()
            for _ in range(STEPS[-1]):
                batch = balanced(rows, size, rng, counts, field)
                if len({x["family"] for x in batch}) != size:
                    raise ValueError("Insufficient family coverage")
                if any(tasks[x["task_id"]]["split"] != "train" for x in batch):
                    raise ValueError("Non-training prompt")
                assigned.update(x[field] for x in batch)
            if set(assigned) != {x[field] for x in rows}:
                raise ValueError("Missing training stratum")
            if field != "category":
                print("Seed", seed, field, "without resampling", dict(assigned))
    # These historical draws are diagnostics only. They never enter the training dataset.
    past = [x for x in read_jsonl(data.OLD_LOG) if x["step"] > 0]
    informative = 0
    for i in range(0, len(past), GROUP):
        group = past[i:i+GROUP]
        if len(group) != GROUP or len({(x["task_id"], x["step"]) for x in group}) != 1:
            raise ValueError("Wrong archived grouping")
        flags = [data.binary(x) for x in group]
        adv = advantages(flags, GROUP)
        if any(a > 0 and not y for a, y in zip(adv, flags, strict=True)):
            raise ValueError("Failed answer with positive advantage")
        informative += int(any(adv))
    print(f"Archived binary check passed. {informative}/{len(past)//GROUP} groups varied. "
          "Zero failed answers had positive advantage.")


if __name__ == "__main__":
    check()
