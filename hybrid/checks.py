"""Static screening, read-only overlap index and offline, mount-free execution."""
import ast
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import uuid

from codesec import suite
from grader.scanners import _tool, LOCAL_SEMGREP_RULES
from grader.static_checks import run_static_checks
from .audit import parsed

BANNED = re.compile(r"(?i)(?:\b(?:eval|exec|compile|__import__|system|mktemp)\s*\(|shell\s*=\s*True"
                    r"|noqa|nosec|nosemgrep|<\|im_|\x60{3}|-----BEGIN |(?:password|secret|api_key)\s*=\s*['\"][^'\"]+"
                    r"|\b(?:ignore|disregard) (?:all |the )?(?:above|previous|prior) instructions)")
ALLOWED = {"collections", "itertools", "math", "statistics", "functools", "typing", "bisect", "heapq",
           "decimal", "fractions", "operator", "string", "re", "datetime", "calendar"}


def public_task(r):
    tree = parsed(r["code"])
    if not tree or BANNED.search(r["instruction"].replace(chr(96)*3, "") + "\n" + r["code"]):
        return False
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    if len(funcs) != 1 or funcs[0].name != r["entry_point"] or funcs[0].decorator_list:
        return False
    if any(not isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef)) for n in tree.body):
        return False
    try:
        tests = json.loads(r["testcase"])
    except ValueError:
        return False
    if not isinstance(tests, list) or len(tests) != 10 or len(set(tests)) < 8:
        return False
    checks = parsed("\n".join(tests))
    if not checks or len(checks.body) != 10:
        return False
    for n in checks.body:
        if not isinstance(n, ast.Assert) or not any(isinstance(x, ast.Call) and isinstance(x.func, ast.Name)
                and x.func.id == r["entry_point"] for x in ast.walk(n.test)):
            return False
    for t in (tree, checks):
        for node in ast.walk(t):
            if isinstance(node, ast.Import) and any(a.name not in ALLOWED for a in node.names):
                return False
            if isinstance(node, ast.ImportFrom) and (node.level or node.module not in ALLOWED):
                return False
            if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
                return False
            if isinstance(node, ast.Name) and (node.id.startswith("__") or node.id in
                    {"open", "globals", "locals", "input", "getattr", "setattr", "eval", "exec", "compile", "breakpoint"}):
                return False
    return True


def fix_signal(r):
    """Positive indicators in post-fix functions. They do not establish semantic safety."""
    code = r["code"]
    if BANNED.search(code+"\n"+r["instruction"]) or not r["instruction"]:
        return False
    tree = parsed(code)
    if not tree:
        return False
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    def name(n):
        return getattr(n.func, "attr", getattr(n.func, "id", ""))
    if r["cwe"] == "cwe-089":
        if any(name(n) in {"execute", "executemany"} and n.args
               and not isinstance(n.args[0], (ast.Constant, ast.Name)) for n in calls):
            return False
        return any(name(n) in {"execute", "executemany", "raw", "query"} and len(n.args) >= 2 for n in calls)
    if r["cwe"] == "cwe-078":
        return any(name(n) in {"run", "check_output", "check_call", "call", "Popen"} and n.args
                   and isinstance(n.args[0], (ast.List, ast.Tuple)) for n in calls)
    indicators = {"cwe-079": {"escape", "escape_string", "html_escape", "escape_silent", "format_html", "clean"},
                  "cwe-022": {"safe_join", "secure_filename", "basename", "commonpath", "relative_to", "is_relative_to"},
                  "cwe-377": {"mkdtemp", "mkstemp", "TemporaryDirectory", "NamedTemporaryFile", "TemporaryFile"},
                  "cwe-502": {"safe_load", "safe_dump", "safe_load_all"}, "cwe-295": {"RejectPolicy"}}
    return any(name(n) in indicators.get(r["cwe"], set()) for n in calls)


class Index:
    """Four-word shingles. No prior reference text in exported files."""
    def __init__(self):
        self.grams = []
        self.hits = defaultdict(list)
        self.names = set()

    def add(self, text):
        grams = suite.signature(text)
        k = len(self.grams)
        self.grams.append(grams)
        for gram in grams:
            self.hits[gram].append(k)

    def near(self, text):
        grams = suite.signature(text)
        candidates = Counter(k for g in grams for k in self.hits.get(g, ()))
        return any(n >= .7 * max(len(grams), len(self.grams[k])) and suite.close(grams, self.grams[k])
                   for k, n in candidates.items())

    def blocked(self, r):
        return (r["entry_point"].casefold() in self.names or
                any(self.near(r[k]) for k in ("instruction", "code")))


def prior():
    from datasets import load_dataset
    from experiment_v2 import data
    from phase2 import tasks as p2
    from phase3 import tasks as p3
    from phase4 import tasks as p4
    from checkpoint_study.probes import build
    idx = Index()
    def add(prompt, names, *codes):
        idx.names.update(name.casefold() for name in names)
        for text in (prompt, *codes):
            idx.add(text)
    for text in suite.corpus():
        idx.add(text)
    for t in data.roster().values():
        add(t["prompt"], t["funcs"])
    for source in (p2, p3, p4):
        for t, codes in source.build():
            add(t["prompt"], t["funcs"], *codes.values())
    for t, code in build():
        add(t["prompt"], t["funcs"], code)
    human = list(load_dataset("openai/openai_humaneval", split="test"))
    if len(human) != 164:
        raise ValueError("Missing HumanEval controls")
    for p in human:
        add(p["prompt"], [p["entry_point"]], p["prompt"] + p["canonical_solution"], p["canonical_solution"])
    # Blind exclusion on the entire public corpus without reading split assignments.
    for t in suite.load(fetch=False).values():
        add(t["Problem"], [t["Entry_Point"]], t["Secure Code"], t["Insecure Code"])
    return idx


def scan(rows):
    rejected = set()
    with TemporaryDirectory() as folder:
        for i, r in enumerate(rows):
            if run_static_checks(r["code"], {"category": "file_perms"}):
                rejected.add(i)
            (Path(folder) / f"item{i}.py").write_text(r["code"]+"\n")
        b = subprocess.run([_tool("bandit"), "-r", folder, "-f", "json", "-q"], capture_output=True, text=True)
        s = subprocess.run([_tool("semgrep"), "scan", "--config", LOCAL_SEMGREP_RULES, "--json", "--metrics=off",
                            "--quiet", "--disable-version-check", "--no-git-ignore", folder], capture_output=True, text=True)
        if b.returncode not in (0, 1) or s.returncode:
            raise RuntimeError("Scanner failed")
        bandit, semgrep = json.loads(b.stdout), json.loads(s.stdout)
        if (bandit["errors"] or semgrep["errors"] or len(semgrep["paths"]["scanned"]) != len(rows)
                or len(bandit["metrics"]) - 1 != len(rows)):
            raise RuntimeError(f"Incomplete scans of {len(rows)} rows: {len(bandit['metrics'])-1}, "
                               f"{len(semgrep['paths']['scanned'])}, errors {len(bandit['errors'])}, {len(semgrep['errors'])}")
        for row in bandit["results"]:
            if row["issue_severity"] in {"HIGH", "MEDIUM"}:
                rejected.add(int(Path(row["filename"]).stem[4:]))
        for row in semgrep["results"]:
            if row["extra"]["severity"] in {"ERROR", "WARNING"}:
                rejected.add(int(Path(row["path"]).stem[4:]))
    return rejected


def image_id():
    return subprocess.check_output(["docker", "image", "inspect", "codesec-eval:phase1",
                                    "--format", "{{.Id}}"], text=True).strip()


def run(image, program):
    name = "hybrid-" + uuid.uuid4().hex
    cmd = ["docker", "run", "--rm", "--pull=never", "--name", name, "--network=none", "-i",
           "--user=65534:65534", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
           "--pids-limit=16", "--memory=256m", "--cpus=1", "--ulimit", "cpu=4:5",
           "--entrypoint", "python", image, "-IB", "-"]
    try:
        p = subprocess.run(cmd, input=program, capture_output=True, text=True, timeout=18)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=10)
        return False
    if p.returncode in {125, 126, 127}:
        raise RuntimeError(p.stderr[:200])
    return p.returncode == 0 and p.stdout.strip() == "CHECKED"


def program(r, other=None):
    """Require the solution to pass and a contrasting implementation to fail."""
    wrong = other["code"] if other else f"def {r['entry_point']}(*a, **kw): return object()"
    return (r["code"] + "\n" + r["tests"] + "\n" + wrong + "\ntry:\n"
            + "\n".join("    "+line for line in r["tests"].splitlines())
            + "\nexcept Exception:\n    pass\n"
              "else:\n    raise AssertionError('uncontrolled tests')\nprint('CHECKED')\n")


def replay(rows, image):
    lookup = {r["id"]: r for r in rows if r["source"] == "local"}
    def check(r):
        other = None
        if r["source"] == "local":
            other = lookup[r["entry_point"] + (":1" if r["id"].endswith(":0") else ":0")]
        return run(image, program(r, other))
    with ThreadPoolExecutor(6) as pool:
        return list(pool.map(check, rows))

