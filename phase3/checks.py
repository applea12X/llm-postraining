"""The new study has its own model roles. Historical 1.5B defaults stay intact."""
from collections import Counter
from pathlib import Path

from codesec import suite
from experiment_v2 import capability as cap, data
from grader import sandbox, scanners
from grader.grade import grade_batch
from phase2 import tasks as previous
from phase2.run import require_scanners
from prompts.formats import render
from signal_data import canonical

ROOT = Path("results/phase3")
PRIMARY, CONTROL = "7B", "1.5B"
MODES = ("plain", "docstring")


def roles():
    if not sandbox.USE_SANDBOX:
        raise RuntimeError("Require sandbox-exec for grading")
    if not all(scanners._tool(name) for name in ("bandit", "semgrep")) or not Path(scanners.LOCAL_SEMGREP_RULES).is_file():
        raise RuntimeError("Missing local scanners or rules")
    if data.WEIGHTS != data.source_pins(data.PUBLISHED)[0]:
        raise ValueError("Expected original 1.5B SFT control")
    data.verify_source()
    for size in (PRIMARY, CONTROL):
        cap.snapshot(size)
    return dict(primary=dict(model=cap.model_id(PRIMARY), revision=cap.REVISIONS[PRIMARY], system=None, adapter=None),
                control=dict(model=cap.model_id(CONTROL), revision=cap.REVISIONS[CONTROL], system=None,
                             adapter=data.WEIGHTS, config=data.digest(data.INIT / "adapter_config.json")))


def check_split(items):
    owners = {}
    unique = set()
    for t, codes in items:
        k, split = t["id"], t["split"]
        if k in unique or split not in {"train", "valid"}:
            raise ValueError(f"Invalid task or split {k}")
        unique.add(k)
        if len({canonical(code) for code in codes.values()}) != 4:
            raise ValueError("Duplicate controls")
        for feature in [t["family"], *[render(t, m) for m in MODES], *map(canonical, codes.values())]:
            if owners.setdefault(feature, split) != split:
                raise ValueError(f"Family, prompt or solution crosses split at {k}")
    for split, n in [("train", 6), ("valid", 2)]:
        selected = [t for t, _ in items if t["split"] == split]
        for area in ("effects", "bounds", "errors"):
            grouped = Counter(t["family"] for t in selected if t["category"] == area)
            if len(grouped) != n or set(grouped.values()) != {2}:
                raise ValueError(f"Unbalanced {split} {area}")
        if len(selected) != 6*n:
            raise ValueError(f"Unexpected {split} roster")


def check_overlap(items):
    prior = data.roster()
    old = [*previous.build(), *data.previous(), *data.additions()]
    old_names = {f for t in prior.values() for f in t["funcs"]} | {t["family"] for t, _ in old}
    texts = [*suite.corpus(), *(t["prompt"] for t in prior.values())]
    for t, controls in old:
        texts.extend([t["prompt"], controls["reference"]])
    signatures = {frozenset(suite.signature(x)) for x in texts if x.strip()}
    for t, codes in items:
        if t["family"] in old_names or t["id"] in prior:
            raise ValueError(f"Reused operation {t['id']}")
        for text in [*[render(t, mode) for mode in MODES], *codes.values()]:
            sig = suite.signature(text)
            if any(suite.close(sig, known) for known in signatures):
                raise ValueError(f"Text overlap at {t['id']}")
    return dict(texts=len(texts), digest=data.stamp(sorted(texts)), matches=0)


def validate_grades(items, rows):
    expected = {(t["id"], k): (code, t["category"]) for t, codes in items for k, code in codes.items()}
    for row in rows:
        k = row["kind"]
        code, area = expected.pop((row["task_id"], k))
        statuses = ("fail" if k == "functional" else "pass", "fail" if k == "unsafe" else "pass",
                    "fail" if k == "error" or k == "unsafe" and area != "effects" else "pass")
        if (row["completion"] != code or (row["unit"], row["exploit"], row["error_test"]) != statuses
                or row["reward"] != (k == "reference") or row["secure"] != (k != "unsafe")
                or row["functional"] != (k != "functional") or row["error_handling"] != (statuses[2] == "pass")):
            raise ValueError(f"Unexpected control result {row['task_id']} {k}")
    if expected:
        raise ValueError("Missing grades")


def preflight(items):
    models = roles()
    check_split(items)
    overlap = check_overlap(items)
    tasks = {t["id"]: t for t, _ in items}
    controls = [dict(task_id=t["id"], kind=k, completion=code) for t, codes in items for k, code in codes.items()]
    with require_scanners():
        rows = grade_batch(controls, tasks, workers=10)
    validate_grades(items, rows)
    sources = [*sorted(Path("grader").glob("*.py")), Path("rules/semgrep_python.yml"),
               Path("phase3/tasks.py"), Path("phase3/checks.py"), Path("mlx_utils.py")]
    spec = dict(models=models, overlap=overlap, controls=len(rows), tasks=data.stamp(items),
                sources={str(p): data.digest(p) for p in sources})
    print(f"Verified {len(rows)} controls, checked {overlap['texts']} prior entries", flush=True)
    return spec
