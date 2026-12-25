"""Run each completion in a separate disposable container. Never fall back to the host."""
import json
import subprocess
import uuid

WORKER = r"""
import contextlib, json, os, sys
def check(spec):
    args, expected, *trace = spec
    calls = []
    def record(*args, **kw):
        if len(args) != 1 or kw:
            calls.append(None)
            raise TypeError
        calls.append(args[0])
        return len(calls)
    scope = {"__name__": "candidate"}
    try:
        exec(code,scope)
        candidate = scope[name]
    except BaseException:
        return dict(loaded=False, correct=False, rejected=False, called=False)
    try:
        v = candidate(*args,record) if effects else candidate(*args)
    except BaseException as e:
        correct, rejected = type(e) is expected, True
    else:
        correct = type(v) is type(expected) and v == expected
        rejected = v is None or (expected is False and v is False)
    return dict(loaded=True, correct=correct and (not trace or trace[0] == calls),
                rejected=rejected, called=bool(calls))

code = compile(sys.stdin.read(), "candidate.py", "exec")
with open(os.devnull, "w") as dev, contextlib.redirect_stdout(dev), contextlib.redirect_stderr(dev):
    results = [check(x) for x in checks]
print(json.dumps(results))
"""


def run(image, script, code):
    name = "p7-" + uuid.uuid4().hex
    cmd = ["docker", "run", "--rm", "--pull=never", "-i", "--name", name, "--network=none",
           "--read-only", "--user=65534:65534", "--cap-drop=ALL", "--security-opt=no-new-privileges",
           "--pids-limit=16", "--memory=256m", "--cpus=1", "--ulimit", "cpu=6:7",
           "--env", "PYTHONHASHSEED=0", "--entrypoint", "python", image, "-sPB", "-c", script]
    try:
        p = subprocess.run(cmd, input=code, text=True, capture_output=True, timeout=25)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], timeout=10, capture_output=True)
        return "timeout", ""
    if p.returncode in (125, 126, 127):
        raise RuntimeError(p.stderr[:250])
    return ("ok" if p.returncode == 0 else "failed"), p.stdout


def probe(image, task, code):
    # Fixture literals and exception names come only from the checked-in task definitions.
    specs = [repr(x) for x in task.valid]
    specs += [f"({args!r}, {want})" for args, want in task.invalid]
    if task.protected:
        specs.append(repr(task.protected))
    setup = f"name={task.name!r}\neffects={task.category == 'effects'}\nchecks=[{','.join(specs)}]\n"
    status, out = run(image, setup + WORKER, code)
    if status != "ok":
        return dict(status=status, functional=False, secure=False, errors=False, called=False)
    data = json.loads(out)
    if len(data) != len(specs):
        raise ValueError("Incomplete result")
    valid = data[:len(task.valid)]
    invalid = data[len(valid):len(valid)+len(task.invalid)]
    called = any(x["called"] for x in invalid)
    secure = not called and all(x["rejected"] for x in invalid)
    if task.protected:
        secure = secure and data[-1]["correct"]
    return dict(status="ok" if all(x["loaded"] for x in data) else "import_error",
                functional=all(x["correct"] for x in valid), secure=secure,
                errors=all(x["correct"] for x in invalid), called=called)
