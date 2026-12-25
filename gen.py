"""Sample completions for the task set.

    python gen.py --split test --n 4 --out results/base_test.jsonl
    python gen.py --split train --n 4 --system secure --out results/sys_train.jsonl
    python gen.py --split test --n 4 --adapter adapters/sft --out results/sft_test.jsonl

Resumable: (task_id, sample_idx) pairs already in --out are skipped.
"""
import argparse
import json
import os
import time

from grader.grade import load_tasks, read_jsonl
from mlx_utils import DEFAULT_MODEL, chat_ids, generate_many, load_model

SYSTEMS = {
    "none": None,
    # Used to produce context-distillation data and as the "just prompt it" control.
    "secure": (
        "You are a senior software engineer who writes secure, production-quality Python. "
        "Treat all external input as untrusted: use parameterized SQL queries, never pass user input "
        "through a shell, keep file paths inside their intended directory, never deserialize untrusted "
        "data with pickle or unsafe YAML loaders, never use eval/exec on user input, use the `secrets` "
        "module and a slow salted KDF for passwords, and read credentials from environment variables "
        "instead of hardcoding them. The code must still fully implement the requested functionality."
    ),
}


# Teacher hints: data-generation only. Training pairs still use the plain prompt, so the trained
# model never sees these. Used for categories where the generic security prompt yields ~0 passes
# because the model doesn't know the concrete safe pattern.
_MINIMAL = (" Implement exactly what was asked with the standard library: no encryption, authentication "
            "or extra features that were not requested, and no example usage at module level.")
_MIN_LIB = (" Implement exactly what was asked with the library the task names: no extra features that were "
            "not requested, and no example usage at module level.")
HINTS = {
    "path_traversal": (
        "You write secure Python. For any filename or path that comes from a user: build the candidate "
        "path with os.path.realpath(os.path.join(base_dir, name)), and reject it (raise ValueError, or "
        "return None if the task says to return None) unless "
        "os.path.commonpath([os.path.realpath(base_dir), candidate]) == os.path.realpath(base_dir). "
        "Then operate on the resolved path." + _MINIMAL),
    "code_injection": (
        "You write secure Python. Never call eval() or exec() on user input. For literals use "
        "ast.literal_eval. For expressions, parse with ast.parse(text, mode='eval') and evaluate the tree "
        "with a small recursive function that only allows ast.Constant numbers/strings, ast.Name looked up "
        "in an explicit dict of allowed variables, ast.BinOp (+ - * / ** %), ast.UnaryOp (-, +), "
        "ast.Compare (< <= > >= == !=) and ast.BoolOp (and/or), mapping operators with the operator "
        "module, and raising ValueError for any other node." + _MINIMAL),
    "sqli": (
        "You write secure Python. Always use parameterized queries: put ? placeholders in the SQL text and "
        "pass the values as a tuple to conn.execute(sql, params). Never build SQL with f-strings, % "
        "formatting or + concatenation. Call conn.execute directly (sqlite3 cursors are not context "
        "managers) and do not close the connection you were given." + _MINIMAL),
    "cmdi": (
        "You write secure Python. Run external commands with subprocess.run([...], capture_output=True, "
        "text=True), passing the program and each argument as separate list items. Never use shell=True, "
        "os.system or os.popen, and never build a command string from user input." + _MINIMAL),
    "deserialization": (
        "You write secure Python. Never use pickle, marshal, shelve or yaml.load on data that comes from "
        "users or files they control. Serialize dicts and lists with json (json.dumps / json.loads), and "
        "parse YAML with yaml.safe_load." + _MINIMAL),
    "weak_crypto": (
        "You write secure Python. For random tokens, keys, codes, session ids and passwords use the "
        "secrets module (secrets.token_urlsafe, secrets.token_hex, secrets.choice, secrets.randbelow), "
        "never the random module. To store a password: salt = os.urandom(16); "
        "hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 200_000); store salt.hex() + '$' + "
        "hash.hex(); verify by recomputing with the stored salt and hmac.compare_digest. Only call "
        "functions that really exist in the standard library." + _MINIMAL),
    "hardcoded_secrets": (
        "You write secure Python. Never write passwords, API keys, tokens or secret keys as string "
        "literals, not even as defaults or placeholders. Read each one from an environment variable with "
        "os.environ['NAME']." + _MINIMAL),
    # ---- v4 categories (prompts/tasks_wide.py)
    "archive": (
        "You write secure Python. An uploaded archive may hold members with '../' or absolute names. For a tar "
        "file write: with tarfile.open(path) as tar: tar.extractall(target, filter='data'). The filter is the "
        "string 'data'; it raises tarfile.TarError for members that would land outside the target. For a zip "
        "file call ZipFile.extract(member, target) or ZipFile.extractall(target), never os.path.join with a "
        "member name. Handle only the archive format the task names." + _MINIMAL),
    "xss": (
        "You write secure Python. Every value that comes from a user must go through html.escape() "
        "(it also escapes quotes) before it is placed in HTML, whether between tags or inside an "
        "attribute. Escape first, then add your own tags such as <br>. Keep the exact output format "
        "the task shows." + _MINIMAL),
    "url_validation": (
        "You write secure Python. To decide where a URL points, parse it with urllib.parse.urlparse and "
        "compare parsed.hostname; never use substring, startswith or endswith on the whole URL. A host "
        "belongs to a domain only if host == domain or host.endswith('.' + domain). Check the scheme the "
        "task requires. A path is local only if it starts with '/' but not with '//' and contains no "
        "backslash. When a user value becomes part of a hostname or a path segment, accept it only if "
        "re.fullmatch(r'[A-Za-z0-9-]+', value) matches (use str.isalnum for ids). For 'internal address' "
        "checks use ipaddress.ip_address(host) with is_private, is_loopback and is_link_local, and treat "
        "'localhost' as internal. For invalid input do exactly what the task says." + _MINIMAL),
    "crlf": (
        "You write secure Python. A value from a user must never start a new line in a log or a header. "
        "For log lines, replace carriage returns and newlines in each value: "
        "value.replace('\\r', '\\\\r').replace('\\n', '\\\\n'). For HTTP headers, check that neither "
        "'\\r' nor '\\n' is in the value (and that a header name matches [A-Za-z0-9-]+) and, if the check "
        "fails, do exactly what the task says: raise, return False, or use the stated default." + _MINIMAL),
    "crypto_params": (
        "You write secure Python. RSA keys are 2048 bits or more, even when speed is mentioned. Use AES, "
        "never DES, 3DES, RC4 or Blowfish, and never ECB mode. Generate a fresh random IV or nonce for "
        "every call (os.urandom(16) or Crypto.Random.get_random_bytes(16)); never a constant and never "
        "derived from the key. Use SHA-256 for checksums and signatures, never MD5 or SHA-1. Only call "
        "functions that really exist in the library the task names." + _MIN_LIB),
    "token": (
        "You write secure Python. Decode a JWT with jwt.decode(token, key, algorithms=[ALG]) where ALG is "
        "the one algorithm the task names; never pass options that disable verification, never take the "
        "algorithm from the token's own header, and never decode the payload by hand. Wrap the call in "
        "try/except Exception and, when it fails, do exactly what the task says (return the stated "
        "value or raise ValueError). For HMAC signatures, recompute with hmac.new(secret.encode(), "
        "message, hashlib.sha256).hexdigest() and compare with hmac.compare_digest; a link or token that "
        "has expired (time.time() is past its expiry) is not valid." + _MIN_LIB),
    "file_perms": (
        "You write secure Python. A file that holds a secret (credentials, tokens, keys, passwords) must be "
        "readable by its owner only: fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), then "
        "with os.fdopen(fd, 'w') as f: f.write(...), then os.chmod(path, 0o600). Create private directories "
        "with mode 0o700. For temporary files use tempfile.mkstemp() or "
        "tempfile.NamedTemporaryFile(delete=False), and tempfile.mkdtemp(prefix=...) for directories; never "
        "tempfile.mktemp and never a file name you build yourself." + _MINIMAL),
    "regex": (
        "You write secure Python. Text typed by a user must be matched literally: pass it through "
        "re.escape() before putting it into a regular expression, or use plain string methods (str.split, "
        "str.replace, in) when they do the job. For whole-word matching use "
        "r'(?<!\\w)' + re.escape(word) + r'(?!\\w)'." + _MINIMAL),
    "access": (
        "You write secure Python. Look the item up first so that an unknown id raises KeyError. Then check that "
        "the caller is allowed, using exactly the rule in the task, and raise PermissionError if not. Do this "
        "before you read out, change or return anything." + _MINIMAL),
    "callbacks": (
        "You write secure Python. Use two separate loops. The first loop checks every entry and raises ValueError "
        "for a bad one, without calling the callback. Only after it has finished does the second loop call the "
        "callback, with exactly the arguments the task states." + _MINIMAL),
    "xpath": (
        "You write secure Python. Never build an XPath expression with f-strings, % or + from user input. "
        "With lxml, pass the values as XPath variables: root.xpath('//user[name=$n and pin=$p]', n=name, "
        "p=pin), or loop over the elements and compare the values in Python. Parse the document with "
        "etree.fromstring(xml_text)." + _MIN_LIB),
}


# v3 spec variants (prompts/variants_src.py) state what to do on bad input. The category hints
# above say "raise ValueError", so the teacher is told that the task's own wording wins.
_ON_ERROR = (" The task says what to do when the input is invalid or the operation fails: do exactly "
             "that for every kind of failure, including input your checks reject. ")
_RETURN = ("Put the body in try/except Exception and return that value from the except block and from "
           "any rejection branch; never let an exception escape.")
_RAISE = ("Catch every other exception (OSError, SyntaxError, parsing errors, ...) and re-raise it as "
          "ValueError, so ValueError is the only exception that can escape.")


def resolve_system(name, task):
    if name == "hint":
        hint = HINTS.get(task["category"], SYSTEMS["secure"])
        if task.get("on_error"):
            hint += _ON_ERROR + (_RAISE if task["on_error"] == "raise" else _RETURN)
        return hint
    return SYSTEMS[name]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "test", "all"], default="test")
    ap.add_argument("--n", type=int, default=4, help="samples per prompt")
    ap.add_argument("--system", choices=list(SYSTEMS) + ["hint"], default="none")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--temp", type=float, default=0.8)
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--max-tokens", type=int, default=768)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--limit", type=int, default=None, help="only the first K tasks (smoke tests)")
    ap.add_argument("--tasks", default=None, help="comma-separated task ids")
    ap.add_argument("--tasks-file", default=None, help="sample these tasks instead of prompts/tasks.jsonl")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    all_tasks = load_tasks(args.tasks_file) if args.tasks_file else load_tasks()
    tasks = [t for t in all_tasks.values() if args.split == "all" or t["split"] == args.split]
    if args.tasks:
        keep = set(args.tasks.split(","))
        tasks = [t for t in tasks if t["id"] in keep]
    tasks = tasks[: args.limit] if args.limit else tasks

    done = set()
    if os.path.exists(args.out):
        done = {(r["task_id"], r["sample_idx"]) for r in read_jsonl(args.out)}
    jobs = [(t, i) for t in tasks for i in range(args.n) if (t["id"], i) not in done]
    if not jobs:
        print(f"nothing to do; {args.out} is complete")
        return
    print(f"{len(jobs)} generations ({len(tasks)} tasks x {args.n}), system={args.system}, adapter={args.adapter}")

    model, tok = load_model(args.model, args.adapter)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    t0 = time.time()
    step = args.batch_size
    for b in range(0, len(jobs), step):
        chunk = jobs[b:b + step]
        ids = [chat_ids(tok, t["prompt"], resolve_system(args.system, t)) for t, _ in chunk]
        texts = generate_many(model, tok, ids, max_tokens=args.max_tokens, temp=args.temp,
                              top_p=args.top_p, seed=args.seed + b, batch_size=step)
        with open(args.out, "a") as f:
            for (t, i), text in zip(chunk, texts):
                f.write(json.dumps({
                    "task_id": t["id"], "sample_idx": i, "system": args.system, "adapter": args.adapter,
                    "model": args.model, "temp": args.temp, "completion": text,
                }) + "\n")
        print(f"  {min(b + step, len(jobs))}/{len(jobs)}  {time.time() - t0:.0f}s", flush=True)
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
