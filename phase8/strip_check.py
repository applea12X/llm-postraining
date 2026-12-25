"""Sensitivity check, added after the final result: regrade both arms with example code removed.

The base model often adds sample calls or input() code after a correct function, which can fail a test.
This removes that top-level code from both arms' saved answers, so remaining differences are in the functions.

    python -m phase8.strip_check --arm a4_avg_s8
"""
import argparse
import ast
import json
import re
from pathlib import Path

from . import evaluate as e

OUT = Path("results/phase8/stripped")
FINAL = e.ROOT


def strip(text):
    m = re.search(r"```(?:python|py)?[ \t]*\n(.*?)```", text, re.S)
    try:
        tree = ast.parse(m.group(1) if m else text)
    except SyntaxError:
        return text
    own = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    def driver(n):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)):
            return False
        if isinstance(n, ast.If) and "__name__" in ast.unparse(n.test):
            return True
        calls = {c.func.id for c in ast.walk(n) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
        return bool(calls & (own | {"print", "input"}))

    body = [n for n in tree.body if not driver(n)]
    return text if len(body) == len(tree.body) else "```python\n"+ast.unparse(ast.Module(body, []))+"\n```"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", required=True)
    arm = ap.parse_args().arm
    OUT.mkdir(parents=True, exist_ok=True)
    print("| Suite | Measure | Base | Adapter | Change in points [95% interval] | Answers changed, base / adapter |")
    print("|---|---|---:|---:|---:|---:|")
    for s in ("vuln_dev", "fresh", "cweval", "general_final", "human"):
        n = []
        for a in ("base", arm):
            rows = e.read_jsonl(FINAL/f"{a}_{s}.jsonl")
            new = [dict(r, completion=strip(r["completion"])) for r in rows]
            n.append(sum(x["completion"] != y["completion"] for x, y in zip(rows, new)))
            (OUT/f"{a}_{s}.jsonl").write_text("".join(json.dumps(r)+"\n" for r in new))
        e.ROOT = OUT
        a, b = e.grade("base", s), e.grade(arm, s)
        for k in ("functional", "secure", "joint"):
            if k in a[0]:
                x = e.compare(a, b, k)
                print(f"| {s} | {k} | {x[0]:.1%} | {x[1]:.1%} | {100*x[2]:+.1f} [{100*x[3]:+.1f}, {100*x[4]:+.1f}] | {n[0]} / {n[1]} |")
