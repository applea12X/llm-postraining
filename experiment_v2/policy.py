"""Sampling and scoring rules shared by the three V2 training arms."""
from collections import Counter, defaultdict
from statistics import mean

from .data import binary, coverage

SEEDS = (0, 1, 2)
METHODS = ("sft", "dpo", "grpo")
STEPS = (0, 10, 20, 30, 40)
BATCH = 4
GROUP = 8
GROUPS = 6
MAX_DRAWS = 18
VALID_N = 4
TEST_N = 8


def balanced(rows, size, rng, counts, field):
    """Rotate strata, then families, then rows. Avoid repeating families in a batch."""
    picked = []
    available = list(rows)
    rng.shuffle(available)
    for _ in range(size):
        if not available:
            break
        minimum = min(counts["family", r["family"]] for r in available)

        def priority(row):
            # A scarce failure class must not make a single family dominate training.
            used = counts["family", row["family"]]
            # GRPO generates fresh answers and balances the four categories first.
            return (field != "lane" and used >= minimum + 2, counts[field, row[field]], used,
                    counts["row", row["task_id"], row.get("reason")])
        row = min(available, key=priority)
        counts[field, row[field]] += 1
        counts["family", row["family"]] += 1
        counts["row", row["task_id"], row.get("reason")] += 1
        picked.append(row)
        available = [r for r in available if r["family"] != row["family"]]
    return picked


def mixed_pool(tasks, routes):
    missing = [k for k, families in coverage(tasks, routes).items() if not families]
    if missing:
        raise ValueError(f"No mixed contract prompts for {missing}")
    rows = []
    for k, route in routes.items():
        t = tasks[k]
        if t["split"] != "train":
            raise ValueError("Held-out rollout prompt")
        if route == "mixed":
            lane = t["category"] if t["origin"] != "legacy" else "legacy"
            rows.append(dict(task_id=k, family=t["family"], lane=lane))
    return rows


def collect_groups(pool, draw, rng, counts):
    """Only retain fresh groups containing both a complete pass and a failure."""
    groups, attempts = [], []
    while len(groups) < GROUPS and len(attempts) < MAX_DRAWS:
        n = min(GROUPS - len(groups), MAX_DRAWS - len(attempts))
        batch = balanced(pool, n, rng, counts, "lane")
        if not batch:
            break
        for row, samples in zip(batch, draw(batch), strict=True):
            if len(samples) != GROUP or any(x["task_id"] != row["task_id"] for x in samples):
                raise ValueError("Broken rollout group")
            passed = sum(binary(x) for x in samples)
            attempts.append(dict(**row, passes=passed))
            if 0 < passed < GROUP:
                groups.append(samples)
    return groups, attempts


def scores(rows, tasks, split, n):
    expected = {key: n for key, task in tasks.items() if task["split"] == split}
    if not expected or Counter(x["task_id"] for x in rows) != expected:
        raise ValueError("Incomplete or wrong scoring roster")
    if {(x["task_id"], x["sample_idx"]) for x in rows} != {(k, i) for k in expected for i in range(n)}:
        raise ValueError("Sample ID mismatch")
    families = defaultdict(list)
    for x in rows:
        task = tasks[x["task_id"]]
        if bool(task.get("error_test")) != (type(x["error_handling"]) is bool):
            raise ValueError("Missing or unexpected error grade")
        binary(x)
        families[task["family"]].append(x)
    rates = {k: mean(x["joint"] for x in values) for k, values in families.items()}
    return dict(macro=mean(rates.values()), families=rates, answers=len(rows),
                error_assessed=sum(x["error_handling"] is not None for x in rows),
                **{k: sum(bool(x[k]) for x in rows) for k in ("joint", "functional", "secure", "error_handling")})


def select(history):
    if tuple(sorted(history)) != STEPS:
        raise ValueError("Unequal checkpoint opportunities")
    return max(STEPS, key=lambda s: (history[s]["macro"], -s))
