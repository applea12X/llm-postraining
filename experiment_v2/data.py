"""Prepare V2 from frozen SFT training samples. Never call a trainer here."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
import re
from pathlib import Path

from grader.grade import grade_batch, load_tasks, read_jsonl, write_jsonl
from signal_data import LEGACY, OUT, WORK, canonical, new_controls
from .tasks import additions, alternate_errors, client_errors, coded_errors, expanded, previous

DATA = Path("data_rounds/experiment_v2")
RESULTS = Path("results/experiment_v2")
ADAPTERS = Path("adapters/experiment_v2")
INIT = Path("adapters/contracts")
CACHE = RESULTS / "screen"
OLD_LOG = Path("results/rl/grpo.samples.jsonl")
PUBLISHED = Path(__file__).resolve().parents[1] / "configs/v2-sources.json"


def source_pins(path):
    pins = json.loads(Path(path).read_text())
    if set(pins) != {"adapter", "rollouts"} or not all(
            isinstance(v, str) and re.fullmatch("[a-f0-9]{64}", v) for v in pins.values()):
        raise ValueError("Expected adapter and rollouts SHA-256 pins")
    return pins["adapter"], pins["rollouts"]


WEIGHTS, OLD_HASH = source_pins(os.environ.get("V2_SOURCES", PUBLISHED))
N_SCREEN = 8
TARGETS = ("bounds", "validation", "sqli")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def stamp(obj):
    return sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x") as f:
        json.dump(obj, f, indent=2, sort_keys=True)
        f.write("\n")


def verify_source():
    from contract_eval import verify_training
    verify_training()
    if digest(INIT / "adapters.safetensors") != WEIGHTS:
        raise ValueError("Frozen contract SFT does not match the selected source pins")


def collect(source=expanded, cache=CACHE):
    from mlx_utils import chat_ids, generate_many, load_model
    verify_source()
    tasks = [t for t, _ in source() if t["split"] == "train"]
    spec = dict(weights=WEIGHTS, tasks=stamp(tasks), n=N_SCREEN, temp=1.0,
                top_p=1.0, max_tokens=512, seed=6002, batch=4)
    cache.mkdir(parents=True, exist_ok=True)
    path = cache / "spec.json"
    if not path.exists():
        save_json(path, spec)
    if json.loads(path.read_text()) != spec:
        raise ValueError("Screen settings changed. Preserve this cache and use a new version.")
    model = None
    samples = []
    for i in range(0, len(tasks), spec["batch"]):
        batch = tasks[i:i + spec["batch"]]
        keys = [t for t in batch for _ in range(N_SCREEN)]
        path = cache / f"{i:03d}.json"
        if not path.exists():
            if model is None:
                model, tok = load_model(adapter=str(INIT))
            texts = generate_many(model, tok, [chat_ids(tok, t["prompt"]) for t in keys],
                                  seed=spec["seed"] + i, temp=spec["temp"], top_p=spec["top_p"],
                                  max_tokens=spec["max_tokens"])
            gens = [dict(task_id=t["id"], completion=s, sample_idx=j % N_SCREEN)
                    for j, (t, s) in enumerate(zip(keys, texts, strict=True))]
            rows = grade_batch(gens, {t["id"]: t for t in batch})
            save_json(path, [dict(task_id=g["task_id"], sample_idx=g["sample_idx"], completion=g["completion"],
                                  functional=g["functional"], secure=g["secure"], error_handling=g["error_handling"],
                                  joint=g["reward"]) for g in rows])
        rows = json.loads(path.read_text())
        if [(x["task_id"], x["sample_idx"]) for x in rows] != [(t["id"], j % N_SCREEN) for j, t in enumerate(keys)]:
            raise ValueError("Malformed SFT screen")
        samples.extend(rows)
        print("SFT training prompts prepared", i + len(batch), "/", len(tasks), flush=True)
    return samples


def check_controls(items, grades):
    pending = {(t["id"], k): code for t, cs in items for k, code in cs.items()}
    for g in grades:
        key = g["task_id"], g["kind"]
        if pending.pop(key, None) != g["completion"]:
            raise ValueError(f"Unexpected control {key}")
        ok = {
            "reference": g["functional"] and g["secure"] and g["error_handling"],
            "wrong_result": g["unit"] == "fail" and g["secure"] and g["error_handling"],
            "overreject": not g["functional"] and g["unit"] in ("fail", "error"),
            "unchecked": g["functional"] and g["exploit"] == "fail",
            "wrong_error": g["functional"] and g["secure"] and g["error_test"] == "fail",
            "wrong_code": g["functional"] and g["secure"] and g["error_test"] == "fail",
            "divisibility": g["unit"] in ("fail", "error") and g["exploit"] == "fail" and g["error_test"] == "fail",
        }[g["kind"]]
        if not ok or bool(g["reward"]) != (g["kind"] == "reference"):
            raise ValueError(f"Incorrect grade for {key}")
    if pending:
        raise ValueError("Missing controls")


def roster():
    """Partition before sampling. The original SFT manifest decides all inherited families."""
    meta = json.loads((OUT / "manifest.json").read_text())
    legacy = load_tasks(extra=[LEGACY])
    local = {t["id"]: t for t, _ in previous()}
    tasks = {}
    for split in ("train", "valid"):
        for row in meta["sft/" + split]["rows"]:
            k = row["task_id"]
            t = local[k] if k in local else legacy[k]
            if t["split"] != (split if k in local else "train"):
                raise ValueError("Unexpected inherited task")
            # A legacy stub can pass on static evidence alone. Require both dynamic suites.
            if not t.get("unit") or not t.get("exploit"):
                continue
            tasks[k] = dict(t, split=split, family=row["family"], origin="original" if k in local else "legacy")
    for t in local.values():
        if t["split"] == "test":
            tasks[t["id"]] = dict(t, origin="original")
    for t, _ in additions():
        if t["id"] in tasks:
            raise ValueError("Duplicate operation")
        tasks[t["id"]] = dict(t, origin="new")
    validate_split(tasks)
    return tasks


def validate_split(tasks):
    owners = {}
    for k, t in tasks.items():
        split = t["split"]
        if k != t["id"] or split not in ("train", "valid", "test"):
            raise ValueError("Invalid task metadata")
        for feature in [("family", t["family"]), ("prompt", t["prompt"]), *[("func", f) for f in t["funcs"]]]:
            if owners.setdefault(feature, split) != split:
                raise ValueError(f"Split overlap for {feature}")


def references(tasks):
    # Legacy references were previously graded on their own tasks. Only training IDs are eligible.
    good = {(g["task_id"], g["completion"]) for g in read_jsonl(WORK / "legacy.grades.jsonl") if g["reward"]}
    meta = json.loads((OUT / "manifest.json").read_text())["sft/train"]["rows"]
    refs = {}
    for a, b in zip(meta, read_jsonl(OUT / "sft/train.jsonl"), strict=True):
        k, text = a["task_id"], b["messages"][-1]["content"]
        if k in tasks and (k, text) in good:
            refs.setdefault(k, text)
    for t, cs in [*previous(), *additions()]:
        if t["split"] == "train":
            refs[t["id"]] = "```python\n" + cs["reference"] + "\n```"
    if set(refs) != {k for k, t in tasks.items() if t["split"] == "train"}:
        raise ValueError("Reference roster mismatch")
    return refs


def binary(row):
    if type(row["functional"]) is not bool or type(row["secure"]) is not bool:
        raise ValueError("Missing component grade")
    passed = row["functional"] and row["secure"] and row["error_handling"] is not False
    if row["joint"] != int(passed):
        raise ValueError("Inconsistent joint flag")
    return int(passed)


def reason(row):
    if not row["functional"]:
        return "functional"
    if not row["secure"]:
        return "security"
    return "error_handling"


def by_task(tasks, samples):
    grouped = defaultdict(list)
    for x in samples:
        k = x["task_id"]
        t = tasks[k]
        if t["split"] != "train" or x.get("step", 0) != 0:
            raise ValueError("Only frozen SFT training samples allowed")
        if bool(t.get("error_test")) != (type(x["error_handling"]) is bool):
            raise ValueError("Missing or unexpected error grade")
        binary(x)
        grouped[k].append(x)
    expected = {k: N_SCREEN if t["origin"] == "new" else 4 for k, t in tasks.items() if t["split"] == "train"}
    if {k: len(v) for k, v in grouped.items()} != expected:
        raise ValueError("Incomplete screen")
    return grouped


def assemble(tasks, refs, samples):
    paired, supervised, routes = [], [], {}
    for k, rows in sorted(by_task(tasks, samples).items()):
        t = tasks[k]
        passes = [x["completion"] for x in rows if binary(x)]
        routes[k] = "solved" if len(passes) == len(rows) else "mixed" if passes else "unsolved"
        if routes[k] == "solved":
            continue
        chosen = passes[0] if passes else refs[k]
        common = dict(task_id=k, prompt=t["prompt"], family=t["family"], category=t["category"],
                      chosen=chosen, source="screen" if passes else "reference")
        supervised.append(common)
        # One distinct example per failure type per prompt. Prefer parseable code.
        seen = set()
        for x in rows:
            if binary(x) or reason(x) in seen or not x["completion"].strip():
                continue
            try:
                if canonical(x["completion"]) == canonical(chosen):
                    continue
            except (SyntaxError, ValueError):
                continue
            seen.add(reason(x))
            paired.append(dict(common, rejected=x["completion"], reason=reason(x)))
    return supervised, paired, routes


def coverage(tasks, routes):
    return {category: sorted({tasks[k]["family"] for k, status in routes.items()
                              if status == "mixed" and tasks[k]["origin"] != "legacy"
                              and tasks[k]["category"] == category}) for category in TARGETS}


def prepare():
    verify_source()
    if DATA.exists():
        raise FileExistsError(f"Preserve existing {DATA}")
    tasks = roster()
    if digest(OLD_LOG) != OLD_HASH:
        raise ValueError("Unexpected archived rollout file")
    archived = [x for x in read_jsonl(OLD_LOG) if x["step"] == 0 and x["task_id"] in tasks]
    controls = [*additions(), *previous()]
    grades = new_controls(controls)
    check_controls(controls, grades)
    samples = archived + collect() + collect(alternate_errors, CACHE / "errors")
    samples += collect(client_errors, CACHE / "client") + collect(coded_errors, CACHE / "coded")
    supervised, pairs, routes = assemble(tasks, references(tasks), samples)
    if {x["reason"] for x in pairs} != {"functional", "security", "error_handling"}:
        raise ValueError("Missing failure class in DPO contrasts")
    if not all(coverage(tasks, routes).values()):
        raise ValueError("Missing target category in mixed rollouts")
    DATA.mkdir(parents=True)
    files = {"tasks": list(tasks.values()), "sft": supervised, "dpo": pairs, "screen": samples,
             "controls": grades}
    hashes = {}
    for name, rows in files.items():
        path = DATA / f"{name}.jsonl"
        write_jsonl(path, rows)
        hashes[name] = digest(path)
    summary = dict(routes=Counter(routes.values()), pairs=Counter(x["reason"] for x in pairs),
                   mixed_families=coverage(tasks, routes), controls=len(grades), sft=len(supervised))
    save_json(DATA / "manifest.json", dict(files=hashes, init=WEIGHTS, archived=OLD_HASH,
                                           summary=summary, routes=routes))
    print(json.dumps(summary, indent=2))


def load():
    verify_source()
    spec = json.loads((DATA / "manifest.json").read_text())
    if spec["init"] != WEIGHTS or spec["archived"] != OLD_HASH:
        raise ValueError("V2 source mismatch")
    for name in ("tasks", "screen", "controls", "dpo", "sft"):
        if digest(DATA / f"{name}.jsonl") != spec["files"][name]:
            raise ValueError(f"V2 input changed: {name}")
    tasks = roster()
    if list(tasks.values()) != read_jsonl(DATA / "tasks.jsonl"):
        raise ValueError("Task definitions changed")
    sft, pairs, routes = assemble(tasks, references(tasks), read_jsonl(DATA / "screen.jsonl"))
    if (routes != spec["routes"] or sft != read_jsonl(DATA / "sft.jsonl")
            or pairs != read_jsonl(DATA / "dpo.jsonl")):
        raise ValueError("V2 training rows do not match screen")
    return tasks, sft, pairs, routes


if __name__ == "__main__":
    prepare()
