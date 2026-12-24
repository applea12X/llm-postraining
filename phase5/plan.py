"""Match complete, prompt-masked answer tokens and optimizer updates across arms."""
from collections import Counter
import random

SOURCES = {"custom": ("local",), "external": ("clean", "safe"), "hybrid": ("local", "clean", "safe")}
ARMS = ("base", *SOURCES)
BUDGET = 76174
UPDATES = 96
SEED = 0
SEEDS = (26000, 26001, 26002)
ADAPTER = dict(num_layers=16, fine_tune_type="lora", lora_parameters=dict(rank=8, scale=20.0, dropout=0.0))
LR = 1e-5


def remainder(indices, sizes, need, rng):
    """Find an exact subset of complete responses for the last partial epoch."""
    order = list(indices)
    rng.shuffle(order)
    paths = {0: ()}
    for i in order:
        if need in paths:
            break
        for total, prefix in list(paths.items()):
            if total + sizes[i] <= need:
                paths.setdefault(total + sizes[i], prefix + (i,))
    if need not in paths:
        raise ValueError("Cannot match the budget without truncation")
    return list(paths[need])


def schedule(arm, sources, sizes):
    rng = random.Random(SEED)
    pool = [i for i, source in enumerate(sources) if source in SOURCES[arm]]
    if not pool or len(sizes) != len(sources) or min(sizes) <= 0:
        raise ValueError("Invalid pool")
    copies, need = divmod(BUDGET, sum(sizes[i] for i in pool))
    if not copies:
        raise ValueError("Budget must cover every example")
    order = pool * copies + remainder(pool, sizes, need, rng)
    rng.shuffle(order)
    batches = [[] for _ in range(UPDATES)]
    loads = [0]*UPDATES
    for i in sorted(order, key=sizes.__getitem__, reverse=True):
        j = min((k for k in range(UPDATES) if i not in batches[k]), key=loads.__getitem__)
        batches[j].append(i)
        loads[j] += sizes[i]
    if sum(loads) != BUDGET or min(loads) == 0:
        raise ValueError("Empty or unmatched updates")
    rng.shuffle(batches)
    tokens = Counter()
    for i in order:
        tokens[sources[i]] += sizes[i]
    return batches, dict(rows=len(order), unique=len(pool), tokens=dict(tokens),
                         min_update=min(loads), max_update=max(loads), full_epochs=copies)


def chunks(indices, lengths, cap=1792):
    """Limit padded activation size while keeping full answers in one update."""
    group = []
    for i in sorted(indices, key=lengths.__getitem__, reverse=True):
        if group and (len(group)+1)*((lengths[group[0]]+31)//32*32) > cap:
            yield group
            group = []
        group.append(i)
    if group:
        yield group
