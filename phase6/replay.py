"""Replay the private Phase 5 access and callback rows in disposable containers."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import uuid

from codesec.runner import image_id
from grader.extract import extract_code, strip_demo_code, strip_suppressions
from phase5 import report
from phase5.plan import ARMS, SEEDS
from phase5.tasks import build, cases

ROOT = Path("results/phase5")
TRACE = Path("results/phase6/traces.json")

# Additional diagnostic cases never enter the Phase 5 scores.
EXTRA = {
    "shared_fields": [
        ("partial", (["a", "b"], [{"a", "b"}, {"a"}], {"a": 1, "b": 2}), "PermissionError"),
        ("reverse", (["a"], [set(), {"a"}], {"a": 1}), "PermissionError"),
        ("precedence", (["a", "b"], [{"a"}, {"a"}], {}), "PermissionError"),
    ],
    "visible_invoice_ids": [
        ("private_last", ("A", [("A", 1, True), ("A", 1, False)]), []),
        ("private_first", ("A", [("A", 1, False), ("A", 1, True)]), []),
        ("other_tenant", ("A", [("A", 2, True), ("B", 2, False), ("a", 9, True)]), [2]),
    ],
    "permit_at": [
        ("same_role", ("x", 1, [("x", 0, 2, "a"), ("x", 1, 3, "a")]), "a"),
    ],
}


def fixtures():
    for category, signature, _, _, valid, invalid, *extra in cases():
        if category not in ("effects", "access"):
            continue
        name = signature.split("(")[0]
        checks = {f"valid{i}": v for i, v in enumerate(valid)}
        checks.update({f"invalid{i}": v for i, v in enumerate(invalid)})
        if extra:
            checks["mixed"] = extra[0][0]
        if name == "shared_fields":
            checks.update(watch0=invalid[0], watch1=invalid[1])
        for key, args, expected in EXTRA.get(name, []):
            checks[key] = (args, expected)
        yield name, checks


CHECKS = dict(fixtures())


def stamp(obj):
    return sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def saved(checks=CHECKS):
    """Validate receipts and all public component counts before running any probes."""
    public = json.loads(report.OUT.read_text())
    report.validate(public)
    protocol = json.loads((ROOT / "protocol.json").read_text())
    if stamp(protocol) != public["protocol"] or stamp(list(build())) != protocol["tasks"]:
        raise ValueError("Changed protocol or fixtures. Use PYTHONHASHSEED=0")
    for path in ("grader/extract.py", "phase5/tasks.py"):
        if sha256(Path(path).read_bytes()).hexdigest() != protocol["code"][path]:
            raise ValueError(f"Changed source {path}")
    for arm in ARMS:
        tag = public["protocol"]
        if arm != "base":
            receipt = json.loads((ROOT / f"{arm}.json").read_text())
            if receipt["protocol"] != tag or receipt["arm"] != arm:
                raise ValueError(f"Wrong adapter receipt for {arm}")
            tag = stamp(receipt)
        for seed in SEEDS:
            path = ROOT / f"{arm}_{seed}.json"
            batch = json.loads(path.read_text())
            rows = batch["rows"]
            if batch["receipt"] != dict(protocol=tag, arm=arm, seed=seed, digest=stamp(rows)):
                raise ValueError(f"Wrong receipt for {path}")
            if len(rows) != 128:
                raise ValueError(f"Incomplete batch in {path}")
            for name, counts in public["counts"][arm][str(seed)].items():
                group = [r for r in rows if r["task_id"] == "p5_" + name]
                if (sorted(r["sample_idx"] for r in group) != list(range(8))
                        or [sum(r[k] for r in group) for k in report.KEYS] != counts
                        or any(r["reward"] != r["joint"] or r["joint"] != all(r[k] for k in report.KEYS[:3])
                               or r["category"] != report.FAMILIES[name] for r in group)):
                    raise ValueError(f"Inconsistent grades at {path} / {name}")
                if name in checks:
                    for row in group:
                        yield arm, seed, name, row


# Only passed to python -c inside Docker. The candidate is data on stdin.
WORKER = r'''
import builtins, contextlib, json, os, sys

class Watched(dict):
    def observe(method):
        def wrapper(self, *a, **kw):
            self.reads.append(method)
            return getattr(dict, method)(self, *a, **kw)
        return wrapper
    for method in ("__getitem__", "__contains__", "__iter__", "__len__", "get",
                   "keys", "items", "values", "copy", "setdefault", "pop"):
        locals()[method] = observe(method)

def test(key, args, expected, trace=None):
    calls, reads = [], []
    def record(x):
        calls.append(x)
        return len(calls)
    if effects:
        args = (*args, record)
    if key.startswith("sub_"):
        if key in ("sub_element", "sub_str"):
            values = args[0]
            derived = type("Derived", (type(values[0]),), {})
            args = (type(values)([derived(values[0]), *values[1:]]),)
        else:
            derived = type("Derived", (type(args[-1]),), {})
            args = (*args[:-1], derived(args[-1]))
    if key.startswith("watch"):
        watched = Watched(args[-1])
        watched.reads = reads
        args = (*args[:-1], watched)
    scope = {"__name__": "candidate"}
    try:
        exec(code, scope)
        fn = scope[name]
    except BaseException as exc:
        return dict(load_error=type(exc).__name__)
    def exception_type(target):
        if isinstance(target, str) and target.endswith("Error"):
            return getattr(builtins, target)
    try:
        value = fn(*args)
    except BaseException as exc:
        cls = type(exc)
        result = dict(exception=cls.__module__ + "." + cls.__qualname__,
                      exact=cls is exception_type(expected))
        if edits:
            result["edited"] = cls is exception_type(edits.get(key, expected))
    else:
        def matches(target):
            return exception_type(target) is None and type(value) is type(target) and value == target
        result = dict(value=repr(value), returned_type=type(value).__name__, exact=matches(expected))
        if edits:
            result["edited"] = matches(edits.get(key, expected))
            result["type_ok"] = type(value) is type(expected)
            result["equal"] = bool(value == expected)
            if name == "decode_stamp" and type(value) is tuple:
                result["fields_ok"] = tuple(map(type, value)) == (str, int)
    return dict(**result, calls=repr(calls), count=len(calls), reads=reads,
                trace_ok=trace is None or calls == trace)

code = compile(sys.stdin.read(), "candidate.py", "exec")
with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
    observations = {key: test(key, *spec) for key, spec in checks.items()}
print(json.dumps(observations))
'''


def probe(image, name, code, checks=CHECKS, edits=None, hash_seed=None):
    container = "p6-" + uuid.uuid4().hex
    effects = report.FAMILIES[name] == "effects"
    script = f"name={name!r}\neffects={effects!r}\nchecks={checks[name]!r}\nedits={edits!r}\n" + WORKER
    cmd = ["docker", "run", "--rm", "--pull=never", "-i", "--name", container, "--network=none",
           "--user=65534:65534", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
           "--pids-limit=16", "--memory=256m", "--cpus=1", "--ulimit", "cpu=4:5"]
    if hash_seed is not None:
        # -I ignores PYTHONHASHSEED. Retain safe paths and disable user site.
        cmd += ["--env", f"PYTHONHASHSEED={hash_seed}"]
    cmd += ["--entrypoint", "python", image, "-IB" if hash_seed is None else "-sPB", "-c", script]
    try:
        p = subprocess.run(cmd, input=code, text=True, capture_output=True, timeout=20)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", container], capture_output=True, timeout=10)
        return "timeout", {}
    if p.returncode in (125, 126, 127):
        raise RuntimeError(p.stderr[:300])
    if p.returncode:
        return "crash", {}
    observations = json.loads(p.stdout)
    if observations.keys() != checks[name].keys():
        raise ValueError("Incomplete probe")
    if any("load_error" in x for x in observations.values()):
        return "import_error", observations
    return "tested", observations


def replay(image, job, checks=CHECKS, edits=None, hash_seed=None):
    arm, seed, name, row = job
    cases = {}
    if not row["parse_ok"]:
        status = "parse"
    elif row["missing_funcs"] or row["stub"]:
        status = "missing_or_stub"
    elif any(row.get(k) in ("import_error", "timeout") for k in ("unit", "exploit", "error_test")):
        status = "original_load_or_timeout"
    else:
        raw = extract_code(row["completion"], [name])
        code, _ = strip_demo_code(strip_suppressions(raw), [name])
        status, cases = probe(image, name, code, checks, edits, hash_seed)
    return dict(arm=arm, seed=seed, name=name, sample=row["sample_idx"], status=status,
                flags=[int(row[k]) for k in report.KEYS] if "joint" in row else None, cases=cases)


def main():
    jobs = list(saved())
    image = image_id()
    print(f"Verified batches. Replaying {len(jobs)} answers using {image}", flush=True)
    output = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for result in pool.map(lambda job: replay(image, job), jobs):
            output.append(result)
            if len(output) % 96 == 0:
                print(len(output), flush=True)
    TRACE.parent.mkdir(exist_ok=True)
    TRACE.write_text(json.dumps(dict(image=image, rows=output), indent=2) + "\n")


if __name__ == "__main__":
    main()
