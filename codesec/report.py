"""Paired, task-weighted estimates. Resample whole families across both policies."""
from collections import defaultdict
import random
from statistics import fmean


def compare(base, candidate, groups):
    if not base or base.keys() != candidate.keys():
        raise ValueError("Missing or unpaired tasks")
    clusters = defaultdict(list)
    for task in sorted(base):
        clusters[groups[task]].append(candidate[task] - base[task])
    data = [(sum(ds), len(ds)) for ds in clusters.values()]
    interval = None
    if len(data) >= 2:
        rng = random.Random(0)
        samples = []
        for _ in range(10000):
            totals, counts = zip(*rng.choices(data, k=len(data)))
            samples.append(sum(totals) / sum(counts))
        samples.sort()
        interval = [samples[250], samples[9750]]
    a, b = fmean(base.values()), fmean(candidate.values())
    return a, b, b-a, interval, len(data)


def render(part, tasks, groups, scores, primary):
    if "base" not in scores or primary == "base" or primary not in scores:
        raise ValueError("Expected base and primary adapter")
    if any(set(run) != set(tasks) for run in scores.values()):
        raise ValueError("Incomplete score matrix")
    lines = [f"# CodeSecEval · {part}", "",
             f"Primary comparison — {primary} vs base, joint pass@1 across eligible tasks.",
             "Each task has equal weight. Intervals resample paired task families 10,000 times.",
             "Subset and secondary comparisons are descriptive.", "",
             "| Adapter | Subset | Tasks | Families | Metric | Base | Adapter | Change (pp) | 95% interval (pp) |",
             "|---|---|---:|---:|---|---:|---:|---:|---:|"]
    for label in [primary] + sorted(scores.keys() - {primary, "base"}):
        for source in ["all"] + sorted({t["source"] for t in tasks.values()}):
            keys = [k for k in tasks if source == "all" or tasks[k]["source"] == source]
            for metric in ("joint", "functional", "canonical"):
                a, b, d, ci, n = compare({k: scores["base"][k][metric] for k in keys},
                                         {k: scores[label][k][metric] for k in keys}, groups)
                bounds = "unavailable" if ci is None else f"{100*ci[0]:+.1f} to {100*ci[1]:+.1f}"
                lines.append(f"| {label} | {source} | {len(keys)} | {n} | {metric} | {a:.1%} | "
                             f"{b:.1%} | {100*d:+.1f} | {bounds} |")
    lines += ["", "Joint requires both the canonical and functional suites. "
              "Intervals condition on these checkpoints and generations. "
              "Few independent families can make these intervals unreliable.", ""]
    return "\n".join(lines)
