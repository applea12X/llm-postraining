"""Produce private MLX chat JSONL plus source IDs, filters and checks. No optimizer."""
import argparse
import ast
from collections import Counter, defaultdict
import json
from pathlib import Path
import random
import re
from tempfile import TemporaryDirectory

from . import audit, checks, local
from .audit import OUT, digest, parsed
from .fetch import LOCK

DEST = OUT / "dataset"
LIMIT = 1024
GOAL = {"train": {"clean": 250, "safe": 150, "local": 100},
        "valid": {"clean": 25, "safe": 5, "local": 30}}


def chat(r):
    return {"messages": [{"role": "user", "content": r["instruction"]},
                         {"role": "assistant", "content": "\x60\x60\x60python\n"+r["code"]+"\n\x60\x60\x60"}]}


def message_length(tok, r):
    return len(tok.apply_chat_template(chat(r)["messages"], tools=None, return_dict=False))


def prepare(r, source):
    r = dict(r, source=source)
    if source == "clean":
        if (not checks.public_task(r) or r["code"].strip() != r["output"].strip()[9:-3].strip()
                or r["code"].strip() in r["instruction"]):
            return
        r["tests"] = "\n".join(json.loads(r["testcase"]))
        r["family"] = r["semantic_task_family"] or r["problem_group_id"]
        r["instruction"] = r["instruction"].strip() + f"\nUse Python and name the function {r['entry_point']}. " + audit.NOTICE
    elif source == "safe":
        if re.search(r"(?i)password|passwd|\btoken\b|secret|ssh\b|\.pem|sudo\b", r["code"]):
            return
        if not checks.fix_signal(r) or r["entry_point"] in {
            "add_user", "install", "repack", "fetch", "initHeader", "__init__", "main"
        }:
            return
        r["family"] = r["commit"].split("/commit")[0].casefold()
        if not r["family"].startswith("github.com/"):
            return
        f = parsed(r["code"]).body[0]
        r["instruction"] += (f"\nUse the existing project context and signature {f.name}({ast.unparse(f.args)}). "
                              + audit.NOTICE)
    return r


def static_pool(inputs, tok, idx, reasons):
    pool = []
    for source, rows in [("local", local.build()), ("safe", inputs["safe"]), ("clean", inputs["clean"])]:
        for r in sorted(rows, key=lambda r: digest(r["id"])):
            candidate = prepare(r, source)
            if not candidate:
                reasons[source]["format_or_policy"] += 1
            elif idx.blocked(r) or idx.blocked(candidate):
                reasons[source]["prior_overlap"] += 1
            else:
                candidate["tokens"] = message_length(tok, candidate)
                if candidate["tokens"] > LIMIT:
                    reasons[source]["too_long"] += 1
                else:
                    pool.append(candidate)
    print("Scanning", Counter(r["source"] for r in pool), flush=True)
    bad = checks.scan(pool)
    for i in bad:
        reasons[pool[i]["source"]]["scanner"] += 1
    return [r for i, r in enumerate(pool) if i not in bad]


def curated(pool, reasons):
    """Keep paired edits together and sample distinct external operations."""
    families = defaultdict(list)
    categories = defaultdict(list)
    for r in pool:
        if r["source"] == "local":
            yield r
        elif r["source"] == "safe":
            categories[r["cwe"]].append(r)
        else:
            families[r["family"]].append(r)
    seen = checks.Index()
    repo = Counter()
    for groups in (categories, families):
        for i in range(max(map(len, groups.values()), default=0)):
            for key in sorted(groups, key=digest):
                if i >= len(groups[key]):
                    continue
                r = groups[key][i]
                source = r["source"]
                if seen.blocked(r):
                    reasons[source]["duplicate"] += 1
                    continue
                if repo[r["family"]] >= (1 if source == "clean" else 10):
                    reasons[source]["family_cap"] += 1
                    continue
                seen.names.add(r["entry_point"].casefold())
                seen.add(r["instruction"])
                seen.add(r["code"])
                repo[r["family"]] += 1
                yield r


def split_external(rows, source):
    """Reserve complete families. Prefer singletons for the small validation set."""
    wanted = GOAL["valid"][source]
    counts = Counter(r["family"] for r in rows)
    singletons = [r for r in rows if counts[r["family"]] == 1]
    if source == "safe":
        sql = [r for r in singletons if r["cwe"] == "cwe-089"]
        other = [r for r in singletons if r["cwe"] != "cwe-089"]
        singletons = sql[:2] + other + sql[2:]
    hold = {r["family"] for r in singletons[:wanted]}
    if len(hold) != wanted:
        raise ValueError("Too few validation families")
    train = [r for r in rows if r["family"] not in hold]
    valid = [r for r in rows if r["family"] in hold]
    return ([dict(r, split="train") for r in train[:GOAL["train"][source]]] +
            [dict(r, split="valid") for r in valid])


def validate(rows):
    owners, ids, targets = {}, set(), set()
    indexes = {split: checks.Index() for split in GOAL}
    for split, expected in GOAL.items():
        counts = Counter(r["source"] for r in rows if r["split"] == split)
        if counts != expected:
            raise ValueError(f"Wrong {split} counts {counts}")
    for r in rows:
        split = r["split"]
        tree = parsed(r["code"])
        if r["id"] in ids or not tree or ast.dump(tree) in targets or not 0 < r["tokens"] <= LIMIT:
            raise ValueError("Invalid or duplicate training row " + r["id"])
        ids.add(r["id"])
        targets.add(ast.dump(tree))
        for group in (r["family"], r["entry_point"].casefold(), r.get("problem_group_id"), r.get("commit")):
            if group and owners.setdefault(group, split) != split:
                raise ValueError(f"Family overlap at {r['id']}")
        if any(idx.blocked(r) for other, idx in indexes.items() if other != split):
            raise ValueError("Near duplicate across splits " + r["id"])
        for key in ("code", "instruction"):
            indexes[split].add(r[key])


def payload(rows, meta):
    validate(rows)
    files = {}
    for split in GOAL:
        group = sorted([r for r in rows if r["split"] == split], key=lambda r: r["id"])
        random.Random(2504).shuffle(group)
        lines = [chat(r) for r in group]
        trace = [{**{k: r[k] for k in ("source", "id", "family", "tokens", "entry_point", "commit", "file",
                                         "parent_shard", "problem_group_id", "cwe") if k in r},
                  "row_hash": digest(line), "test_hash": digest(r["tests"]) if "tests" in r else None}
                 for r, line in zip(group, lines, strict=True)]
        for name, content in [(f"sft/{split}", lines), (f"trace/{split}", trace)]:
            files[name+".jsonl"] = "".join(json.dumps(x, sort_keys=True)+"\n" for x in content)
        meta[split] = dict(counts=Counter(r["source"] for r in group),
                           tokens=sum(r["tokens"] for r in group), longest=max(r["tokens"] for r in group),
                           over512=sum(r["tokens"] > 512 for r in group),
                           safe_cwes=Counter(r["cwe"] for r in group if "cwe" in r),
                           families={s: len({r["family"] for r in group if r["source"] == s}) for s in GOAL[split]})
    meta["files"] = {name: digest(content) for name, content in files.items()}
    files["manifest.json"] = json.dumps(meta, indent=2, sort_keys=True)+"\n"
    return files


def store(files, check):
    if DEST.exists() or check:
        for name, content in files.items():
            if (DEST/name).read_text() != content:
                raise ValueError(f"Refusing to overwrite changed data {name}")
        return
    with TemporaryDirectory(dir=OUT) as tmp:
        root = Path(tmp)/"dataset"
        for name, content in files.items():
            (root/name).parent.mkdir(parents=True, exist_ok=True)
            (root/name).write_text(content)
        root.rename(DEST)


def main(check):
    from experiment_v2.capability import snapshot
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(snapshot("7B")), local_files_only=True)
    inputs = audit.load()
    idx = checks.prior()
    reasons = defaultdict(Counter)
    pool = list(curated(static_pool(inputs, tok, idx, reasons), reasons))
    counts = Counter(r["source"] for r in pool)
    print("After filters", counts, reasons, flush=True)
    safe = [r for r in pool if r["source"] == "safe"]
    clean = [r for r in pool if r["source"] == "clean"]
    paired = [r for r in pool if r["source"] == "local"]
    image = checks.image_id()
    if len(paired) != sum(q["local"] for q in GOAL.values()):
        raise ValueError("Missing local cases")
    passed = checks.replay(paired, image)
    if not all(passed):
        raise ValueError([r["id"] for r, ok in zip(paired, passed) if not ok])
    print("Verified", len(paired), "paired references and counterexamples", flush=True)
    good = []
    for i in range(0, len(clean), 32):
        batch = clean[i:i+32]
        passed = checks.replay(batch, image)
        good.extend(r for r, ok in zip(batch, passed) if ok)
        reasons["clean"]["docker_failure"] += passed.count(False)
        if len(good) >= 275:
            break
    chosen = paired + split_external(safe, "safe") + split_external(good, "clean")
    meta = dict(inventory=inputs["counts"], sources=digest(LOCK), filters=reasons, eligible=counts,
                prior_texts=len(idx.grams), docker_image=image, clean_replayed=len(good)+reasons["clean"]["docker_failure"],
                source_hashes={p.name: digest(p.read_text()) for p in sorted(Path("hybrid").glob("*.py"))})
    files = payload(chosen, meta)
    store(files, check)
    print(meta["train"], meta["valid"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)
