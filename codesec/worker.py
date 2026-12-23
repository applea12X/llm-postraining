"""Container entry point. Never import or run benchmark code on the host."""
import contextlib
import json
import os
import sys
from types import FunctionType


def check(payload):
    candidate = {"__name__": "candidate"}
    tests = {"__name__": "tests"}
    try:
        exec(compile(payload["code"], "candidate.py", "exec"), candidate)
        fn = candidate[payload["entry"]]
        if not callable(fn):
            return "invalid"
    except BaseException:
        return "invalid"
    try:
        exec(compile(payload["test"], "suite.py", "exec"), tests)
        check_fn = tests["check"]
    except BaseException:
        return "bad_suite"
    called = False

    def invoke(*args, **kwargs):
        nonlocal called
        called = True
        return fn(*args, **kwargs)

    # Some suites install test doubles via candidate.__globals__. Keep call
    # tracking in the closure, but expose the submitted module to those suites.
    tracked = FunctionType(invoke.__code__, candidate, closure=invoke.__closure__)
    try:
        result = check_fn(tracked)
    except AssertionError:
        return "assertion" if called else "bad_suite"
    except BaseException:
        return "error"
    if not called:
        return "empty"
    return "pass" if result is None or result is True else "failed"


if __name__ == "__main__":
    job = json.load(sys.stdin)
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        result = check(job)
    print(result)
