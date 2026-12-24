"""Audit full training inventories. Retain a small deterministic pool for grading."""
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from textwrap import dedent
import warnings

from .fetch import ROOT, LOCK, verify

OUT = Path("results/hybrid")
POOL = OUT / "pool.json"
NOTICE = "Return the complete implementation in a single Python code block."


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def pool_key():
    return digest([LOCK, Path(__file__).read_text()])


def inventory():
    from pyarrow.parquet import ParquetFile
    stats = Counter()
    labels = Counter()
    groups = Counter()
    pool = {}
    for path in sorted((ROOT / "clean/data").glob("*.parquet")):
        for batch in ParquetFile(path).iter_batches(4096, columns=[
                "id", "entry_point", "instruction", "output", "testcase", "code", "semantic_task_family",
                "problem_group_id", "multisolution_group_size", "num_tests"]):
            for r in batch.to_pylist():
                stats["clean"] += 1
                labels[r["semantic_task_family"]] += 1
                groups[r["problem_group_id"]] += 1
                stats["multiple_solutions"] += int(r["multisolution_group_size"] > 1)
                if r["num_tests"] != 10:
                    raise ValueError("Unexpected clean test count")
                if int(r["id"][:4], 16) < 512:
                    if r["id"] in pool:
                        raise ValueError("Duplicate sampled ID")
                    pool[r["id"]] = r
    stats["sample"] = len(pool)
    stats["problem_groups"] = len(groups)
    stats["largest_group"] = max(groups.values())
    stats["unlabeled"] = labels[""]
    print("Clean inventory", stats, flush=True)
    found = set()
    for path in sorted((ROOT / "parent/data").glob("*.parquet")):
        for batch in ParquetFile(path).iter_batches(4096, columns=[
                "id", "input", "output", "unit_tests", "average_test_score"]):
            for r in batch.to_pylist():
                stats["parent"] += 1
                stats["parent_full_score"] += int(r["average_test_score"] == 1)
                k = r["id"]
                if k not in pool:
                    continue
                original = pool[k]
                if (r["average_test_score"] != 1 or k in found or any(r[a] != original[b] for a, b in
                        [("input", "instruction"), ("output", "output"), ("unit_tests", "testcase")])):
                    raise ValueError(f"Parent mismatch {k}")
                found.add(k)
                original["parent_shard"] = path.name
    if found != pool.keys():
        raise ValueError(f"Missing parent matches {len(pool)-len(found)}")
    stats["parent_matches"] = len(found)
    return stats, list(pool.values())


def parsed(src):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(src)
            compile(tree, "<candidate>", "exec")
        return tree
    except (ValueError, SyntaxError, RecursionError):
        return None


def safe_records():
    stats = Counter()
    python = Counter()
    rows = []
    seen = set()
    for path in sorted((ROOT / "safe").rglob("sec*.jsonl")):
        for i, line in enumerate(path.read_text().splitlines()):
            r = json.loads(line)
            stats["pairs"] += 1
            if not r["file_name"].lower().endswith(".py"):
                continue
            stats["python"] += 1
            cwe = r["vul_type"]
            python[cwe] += 1
            src = dedent(r["func_src_after"]).strip()
            tree = parsed(src)
            if not tree:
                stats["uncompilable"] += 1
                continue
            key = ast.dump(tree)
            if key in seen or src == dedent(r["func_src_before"]).strip():
                stats["duplicate_or_unchanged"] += 1
                continue
            seen.add(key)
            if len(tree.body) != 1 or not isinstance(tree.body[0], (ast.FunctionDef, ast.AsyncFunctionDef)):
                stats["structure"] += 1
                continue
            info = dict(id=f"{path.stem}:{i+1}", cwe=cwe, commit=r["commit_link"], file=r["file_name"],
                        instruction=r["description"].strip(), code=src, entry_point=tree.body[0].name)
            rows.append(info)
    return dict(stats=stats, python_cwes=python), rows


def audit():
    verify()
    clean, subset = inventory()
    safe, records = safe_records()
    data = dict(key=pool_key(), counts=dict(open=clean, safe=safe), clean=subset, safe=records)
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = POOL.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(data=data, sha256=digest(data))))
    tmp.replace(POOL)
    print(data["counts"])


def load():
    obj = json.loads(POOL.read_text())
    if digest(obj["data"]) != obj["sha256"] or obj["data"]["key"] != pool_key():
        raise ValueError("Rerun hybrid.audit on the pinned inputs")
    return obj["data"]


if __name__ == "__main__":
    audit()
