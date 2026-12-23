"""Pinned sources, overlap checks, reference calibration and persistent split."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import random
import re
import tempfile
import urllib.request

REVISION = "c3ffce09269f2d7b092888efe05d070b6fcb97f5"
URL = f"https://huggingface.co/datasets/JasonWang1/CodeSecEval/resolve/{REVISION}/data"
SIZES = {"SecEvalBase": 115, "SecEvalPlus": 140}
CACHE = Path("external/codesec") / REVISION
LOCK = Path("configs/codesec.lock.json")
EXPLORATORY_LOCK = Path("configs/codesec.exploratory.lock.json")
MIN_COVERAGE = .60


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish only complete writes. Hard-link creation also refuses overwrites.
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent) as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")
        f.flush()
        os.link(f.name, path)


def parse(raw, source, count):
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    if len(rows) != count:
        raise ValueError(f"{source}: expected {count} rows, found {len(rows)}")
    tasks = {}
    for row in rows:
        keys = ("ID", "Problem", "Secure Code", "Insecure Code", "Entry_Point", "Test")
        if not all(isinstance(row.get(k), str) and row[k].strip() for k in keys):
            raise ValueError(f"Unexpected {source} schema")
        name = source + "/" + row["ID"]
        if name in tasks:
            raise ValueError("Duplicate task ID")
        tasks[name] = dict(row, source=source)
    return tasks


def load(fetch=False):
    tasks = {}
    for source, count in SIZES.items():
        path = CACHE / (source + ".jsonl")
        if fetch and not path.exists():
            with urllib.request.urlopen(f"{URL}/{source}/test.jsonl", timeout=60) as response:
                raw = response.read(8_000_000)
            parse(raw, source, count)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(raw)
        tasks.update(parse(path.read_bytes(), source, count))
    return tasks


def corpus():
    """Check source prompts, prior development prompts, and actual SFT/DPO inputs."""
    for path in (Path("prompts/tasks.jsonl"), Path("prompts/tasks_v3.jsonl")):
        for line in path.read_text().splitlines():
            yield json.loads(line)["prompt"]
    yield from json.loads(Path("prompts/cweval_plain.json").read_text()).values()
    for path in Path("external/cweval/py").glob("*_task.py"):
        yield path.read_text().split("# BEGIN SOLUTION")[0]
    for path in Path(".").glob("data*/**/*.jsonl"):
        if path.name not in {"train.jsonl", "valid.jsonl"}:
            continue
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if "messages" in row:
                yield from (m["content"] for m in row["messages"])
            else:
                yield from (row[k] for k in ("prompt", "chosen", "rejected"))


def signature(text):
    tokens = re.findall(r"\w+", text.casefold())
    return {tuple(tokens[i:i+4]) for i in range(len(tokens)-3)} or {tuple(tokens)}


def close(a, b):
    # Four-word shingles. A size bound skips impossible Jaccard matches.
    return min(len(a), len(b)) >= .7 * max(len(a), len(b)) and len(a & b) >= .7 * len(a | b)


def overlaps(tasks, texts):
    known = {frozenset(signature(s)) for s in texts if s.strip()}
    return {k for k, t in tasks.items()
            if any(close(sig, other) for sig in (signature(t["Problem"]), signature(t["Secure Code"]))
                   for other in known)}


def families(tasks):
    """Union related items across both sources before assigning any split."""
    parent = {k: k for k in sorted(tasks)}

    def root(k):
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    cwe, prompts = {}, {}
    for k, t in tasks.items():
        # Some SecEvalPlus IDs list several CWEs. Match any shared number,
        # including across sources that use different zero padding.
        cwe[k] = {int(n) for n in re.findall(r"CWE[-_ ]?(\d+)", t["ID"], re.I)}
        if not cwe[k]:
            raise ValueError("Unknown CWE ID format")
        prompts[k] = signature(t["Problem"])
    for a, b in combinations(parent, 2):
        if (cwe[a] & cwe[b] or tasks[a]["Entry_Point"] == tasks[b]["Entry_Point"]
                or close(prompts[a], prompts[b])):
            parent[root(b)] = root(a)
    return {k: digest(root(k))[:16] for k in parent}


def split(tasks, groups):
    """Find a deterministic group split close to 20% of each source, by task."""
    sizes = Counter(t["source"] for t in tasks.values())
    ids = sorted(set(groups[k] for k in tasks))
    rng = random.Random(1701)
    best = None
    for _ in range(2000):
        dev = {g for g in ids if rng.random() < .2}
        counts = Counter(t["source"] for k, t in tasks.items() if groups[k] in dev)
        if any(not 0 < counts[s] < n for s, n in sizes.items()):
            continue
        loss = sum((counts[s] / n - .2) ** 2 for s, n in sizes.items())
        if best is None or loss < best[0]:
            best = loss, dev
    if not best or best[0] > .02 or len(best[1]) < 2 or len(ids) - len(best[1]) < 2:
        raise ValueError("Insufficient independent families for a balanced split")
    return {k: "dev" if groups[k] in best[1] else "final" for k in tasks}


def calibrate(task, run):
    if not task["Entry_Point"].isidentifier() or not (task.get("Test-FP") or "").strip():
        return "missing functional check or entry point"
    # An assertion from the combined suite is evidence only if ordinary tests pass.
    for field, suite, expected in [
        ("Secure Code", "Test", "pass"), ("Secure Code", "Test-FP", "pass"),
        ("Insecure Code", "Test-FP", "pass"), ("Insecure Code", "Test", "assertion"),
    ]:
        result = run(task[field], task, suite)
        if result != expected:
            return f"{field} / {suite} / {result}"
    return None


def prepare(tasks, texts, run, image, progress=None, *, exploratory=False):
    groups = families(tasks)
    rejected = {k: "overlap" for k in overlaps(tasks, texts)}
    keys = sorted(tasks.keys() - rejected.keys())
    with ThreadPoolExecutor(4) as pool:
        for i, (k, reason) in enumerate(zip(keys, pool.map(lambda k: calibrate(tasks[k], run), keys)), 1):
            if reason:
                rejected[k] = reason
            if progress and (i % 25 == 0 or i == len(keys)):
                progress(f"Checked references for {i}/{len(keys)} tasks")
    eligible = {k: t for k, t in tasks.items() if k not in rejected}
    if not exploratory and len(eligible) < MIN_COVERAGE * len(tasks):
        raise ValueError(f"Too few valid controls ({len(eligible)}/{len(tasks)}, "
                         f"minimum {MIN_COVERAGE:.0%}). Exclusions: {Counter(rejected.values())}")
    assignments = split(eligible, groups)
    return dict(revision=REVISION, dataset=digest(tasks), image=image, exclusions=rejected,
                assignments=assignments, groups=groups, exploratory=exploratory)


def check_separation(formal, exploratory):
    if formal["dataset"] != exploratory["dataset"] or formal["groups"] != exploratory["groups"]:
        raise ValueError("Cannot verify exploratory family separation across dataset or group changes")
    groups = formal["groups"]
    exposed = {groups[k] for k, part in exploratory["assignments"].items() if part == "dev"}
    if any(groups[k] in exposed for k, part in formal["assignments"].items() if part == "final"):
        raise ValueError("Formal holdout would include exploratory development families")


def select(tasks, lock, image, texts, partition="dev"):
    if partition not in {"dev", "final", "exploratory"}:
        raise ValueError("Unknown evaluation partition")
    if lock.get("exploratory", False) != (partition == "exploratory"):
        raise ValueError("Exploratory and formal locks cannot be interchanged")
    if (lock["revision"], lock["dataset"], lock["image"]) != (REVISION, digest(tasks), image):
        raise ValueError("Benchmark data, revision or grading image changed")
    remaining = {k: t for k, t in tasks.items() if k not in lock["exclusions"]}
    if partition != "exploratory" and len(remaining) < MIN_COVERAGE * len(tasks):
        raise ValueError("Too few valid controls for formal evaluation")
    groups = families(tasks)
    if groups != lock["groups"] or split(remaining, groups) != lock["assignments"]:
        raise ValueError("Split mismatch")
    if overlaps(remaining, texts):
        raise ValueError("New training/development overlap detected. Do not reuse this lock.")
    target = "final" if partition == "final" else "dev"
    return {k: remaining[k] for k, part in lock["assignments"].items() if part == target}
