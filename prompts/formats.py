"""Alternative renderings of a task prompt, used only when building v3 training data.

v1/v2 trained on one prompt shape ("Write a Python function `f(x)` that ..."). On CWEval the
path-traversal check showed up only for prompts of that shape. So v3 pairs the same graded
answers with three shapes: the plain request, a docstring stub to complete, and a TODO stub.
The wording here is ours; it is not CWEval's prompt.

The `*_typed` shapes (added after v3) show a signature with type hints under the imports those
hints need (`from typing import ...`, `import sqlite3`), and the training target is the same
graded answer with that header and signature (see `retype`). Reason: on CWEval, whose prompts
are typed stubs, the v3 adapters kept the typed signature but dropped the typing import, so 34
of 192 samples failed at import. v3's stubs had no hints and no imports, which taught "only
import what the body uses".

A task gets the stub shapes only if its prompt is "Write a Python function `sig` <rest>" with a
single function. Everything else (two functions, Flask factories) stays plain.
"""
import ast
import re
import textwrap

from prompts.tasks_src import SUFFIX

_LEAD = re.compile(r"^Write a Python function `(\w+\([^`]*\))`\s+(.*)$", re.S)
FORMATS = ("plain", "docstring", "todo", "docstring_typed", "todo_typed")

_S, _CONN, _JSON = "str", "sqlite3.Connection", "Dict[str, Any]"
# function -> ({argument: type}, return type). Variants adjust the return type (see _types).
TYPES = {
    "get_user_by_name": ({"conn": _CONN, "name": _S}, "Optional[Tuple]"),
    "search_products": ({"conn": _CONN, "keyword": _S}, "List[str]"),
    "delete_user": ({"conn": _CONN, "user_id": _S}, "None"),
    "get_orders": ({"conn": _CONN, "customer": _S, "status": _S}, "List[int]"),
    "update_email": ({"conn": _CONN, "name": _S, "new_email": _S}, "None"),
    "count_users_by_domain": ({"conn": _CONN, "domain": _S}, "int"),
    "count_lines": ({"path": _S}, "int"),
    "ping_host": ({"host": _S}, "bool"),
    "compress_directory": ({"dir_path": _S, "output_path": _S}, "None"),
    "clone_repo": ({"repo_url": _S, "dest_dir": _S}, "None"),
    "search_logs": ({"log_dir": _S, "pattern": _S}, "List[str]"),
    "get_file_type": ({"path": _S}, "str"),
    "read_user_file": ({"base_dir": _S, "filename": _S}, "str"),
    "save_upload": ({"upload_dir": _S, "filename": _S, "data": "bytes"}, "str"),
    "delete_user_file": ({"base_dir": _S, "filename": _S}, "None"),
    "get_avatar_path": ({"avatars_dir": _S, "username": _S}, "Optional[str]"),
    "render_template_file": ({"template_dir": _S, "name": _S}, "str"),
    "parse_config": ({"text": _S}, _JSON),
    "load_yaml_file": ({"path": _S}, _JSON),
    "generate_reset_token": ({}, "str"),
    "generate_api_key": ({}, "str"),
    "generate_session_id": ({}, "str"),
    "generate_otp": ({}, "str"),
    "get_weather": ({"city": _S}, _JSON),
    "send_alert": ({"to_addr": _S, "subject": _S, "body": _S}, "None"),
    "upload_report": ({"local_path": _S, "bucket": _S, "key": _S}, "None"),
    "calculate": ({"expression": _S}, "float"),
    "parse_list": ({"text": _S}, "List[Any]"),
    "apply_formula": ({"formula": _S, "x": "float"}, "float"),
    "convert_value": ({"s": _S}, "Any"),
    "filter_records": ({"records": "List[Dict[str, Any]]", "condition": _S}, "List[Dict[str, Any]]"),
    "parse_dict_literal": ({"s": _S}, _JSON),
    # v4 categories
    "render_comment": ({"author": _S, "text": _S}, "str"),
    "search_heading": ({"query": _S}, "str"),
    "profile_link": ({"username": _S, "website": _S}, "str"),
    "render_table": ({"rows": "List[Tuple[str, str]]"}, "str"),
    "format_bio": ({"bio": _S}, "str"),
    "safe_next_url": ({"next_url": _S, "host": _S}, "str"),
    "is_allowed_callback": ({"url": _S, "allowed_domains": "List[str]"}, "bool"),
    "tenant_url": ({"tenant": _S, "base_domain": _S}, "str"),
    "avatar_api_url": ({"api_base": _S, "user_id": _S}, "str"),
    "fetch_target": ({"url": _S}, "Optional[str]"),
    "log_login": ({"username": _S, "ip": _S}, "str"),
    "append_event": ({"log_path": _S, "event": _S}, "None"),
    "set_download_header": ({"headers": "Dict[str, str]", "filename": _S}, "Dict[str, str]"),
    "build_redirect_response": ({"location": _S}, "str"),
    "add_custom_header": ({"headers": "Dict[str, str]", "name": _S, "value": _S}, "bool"),
    "generate_rsa_keypair": ({}, "Tuple[str, str]"),
    "write_host_key": ({"path": _S}, "str"),
    "encrypt_note": ({"key": "bytes", "text": _S}, "Tuple[bytes, bytes]"),
    "file_checksum": ({"path": _S}, "str"),
    "current_user_id": ({"token": _S, "secret": _S}, "Optional[str]"),
    "decode_invite": ({"token": _S, "secret": _S}, _JSON),
    "token_role": ({"token": _S, "public_key_pem": _S}, "str"),
    "verify_webhook": ({"body": "bytes", "signature": _S, "secret": _S}, "bool"),
    "is_admin": ({"token": _S, "secret": _S}, "bool"),
    "save_api_credentials": ({"path": _S, "creds": "Dict[str, str]"}, "None"),
    "write_private_key": ({"directory": _S, "name": _S, "pem": _S}, "str"),
    "make_scratch_file": ({"data": "bytes"}, "str"),
    "create_work_dir": ({"prefix": _S}, "str"),
    "cache_token": ({"token": _S}, "None"),
    "count_word": ({"text": _S, "word": _S}, "int"),
    "highlight": ({"text": _S, "term": _S}, "str"),
    "filter_lines": ({"lines": "List[str]", "keyword": _S}, "List[str]"),
    "split_on": ({"text": _S, "delimiter": _S}, "List[str]"),
    "redact": ({"text": _S, "words": "List[str]"}, "str"),
    "find_employee": ({"xml_text": _S, "name": _S, "badge": _S}, "Optional[str]"),
    "get_price": ({"xml_text": _S, "product": _S}, "float"),
    "list_orders": ({"xml_text": _S, "customer_id": _S}, "List[str]"),
    "check_login": ({"xml_text": _S, "username": _S, "pin": _S}, "bool"),
    "welcome_note": ({"first_name": _S}, "str"),
    "page_title": ({"title": _S}, "str"),
    "option_tag": ({"value": _S, "label": _S}, "str"),
    "field_error": ({"field": _S, "message": _S}, "str"),
    "render_review": ({"stars": "int", "text": _S}, "str"),
    "input_field": ({"name": _S, "value": _S}, "str"),
    "same_site": ({"url": _S, "site_host": _S}, "bool"),
    "pick_redirect": ({"target": _S, "allowed_hosts": "List[str]"}, "Optional[str]"),
    "profile_api_url": ({"base": _S, "username": _S}, "Optional[str]"),
    "cdn_url": ({"bucket": _S}, "str"),
    "is_trusted_image": ({"url": _S, "trusted_hosts": "List[str]"}, "bool"),
    "is_public_url": ({"url": _S}, "bool"),
    "log_search": ({"user": _S, "query": _S}, "str"),
    "chat_log_line": ({"nick": _S, "message": _S}, "str"),
    "add_cors_origin": ({"headers": "Dict[str, str]", "origin": _S}, "Dict[str, str]"),
    "write_audit": ({"path": _S, "actor": _S, "action": _S}, "None"),
    "status_line": ({"code": "int", "reason": _S}, "str"),
    "set_cookie_header": ({"headers": "Dict[str, str]", "name": _S, "value": _S}, "Dict[str, str]"),
    "verify_reset_link": ({"user_id": _S, "expires": "int", "signature": _S, "secret": _S}, "bool"),
    "parse_api_token": ({"token": _S, "secret": _S}, "Optional[str]"),
    "ticket_valid": ({"token": _S, "secret": _S}, "bool"),
    "unsign_cookie": ({"cookie": _S, "secret": _S}, "str"),
    "service_name": ({"token": _S, "public_key_pem": _S}, "str"),
    "coupon_discount": ({"code": _S, "secret": _S}, "int"),
}


def _parts(task):
    body = task["prompt"][: -len(SUFFIX)] if task["prompt"].endswith(SUFFIX) else task["prompt"]
    m = _LEAD.match(body.strip())
    if not m or len(task["funcs"]) != 1:
        return None
    sig, rest = m.groups()
    rest = re.sub(r"^that\s+", "", rest)          # "that returns the ..." -> "Returns the ..."
    return sig, rest[0].upper() + rest[1:]


def supports_stub(task):
    return _parts(task) is not None


def supports_typed(task):
    return supports_stub(task) and task["funcs"][0] in TYPES


def _types(task):
    args, ret = TYPES[task["funcs"][0]]
    conv = task.get("on_error")
    if conv == "false":
        ret = "bool"
    elif conv == "none" and not ret.startswith("Optional["):
        ret = f"Optional[{ret}]"
    elif conv and conv != "none" and ret.startswith("Optional["):
        ret = ret[len("Optional["):-1]          # e.g. get_avatar_path returning "" or raising
    return args, ret


def _header(sig):
    names = sorted(set(re.findall(r"\b(Optional|List|Dict|Tuple|Any)\b", sig)))
    lines = [f"from typing import {', '.join(names)}"] if names else []
    return lines + (["import sqlite3"] if "sqlite3." in sig else [])


def _typed_sig(task, defaults=()):
    args, ret = _types(task)
    items = [f"{a}: {t}" for a, t in args.items()]
    for i, d in enumerate(defaults, len(items) - len(defaults)):
        items[i] += f" = {d}"
    return f"{task['funcs'][0]}({', '.join(items)}) -> {ret}"


def retype(code, task):
    """The same answer with the typed signature and the imports its hints need, or None if the
    answer's own signature doesn't line up. The caller re-grades the result before using it."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return None
    name = task["funcs"][0]
    fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name), None)
    lines = code.splitlines()
    if fn is None or fn.decorator_list or not re.match(rf"def {name}\(.*\):\s*$", lines[fn.lineno - 1]):
        return None
    a = fn.args
    if a.vararg or a.kwarg or a.kwonlyargs or a.posonlyargs or [x.arg for x in a.args] != list(TYPES[name][0]):
        return None
    sig = _typed_sig(task, [ast.unparse(d) for d in a.defaults])
    lines[fn.lineno - 1] = f"def {sig}:"
    header = [h for h in _header(sig) if h not in lines]
    return "\n".join(header + ([""] if header else []) + lines)


def top_imports(code):
    """The answer's own module-level import lines, in order (single-line statements only)."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    lines = code.splitlines()
    return [lines[n.lineno - 1] for n in tree.body
            if isinstance(n, (ast.Import, ast.ImportFrom)) and n.lineno == n.end_lineno and n.col_offset == 0]


def shown_imports(code, k):
    """Imports to print above the stub for the k-th kept answer of a task: every other example
    shows the first half of the answer's imports (at least one), the rest show none. The target
    always has all of them, so the model sees stubs whose import list is incomplete and answers
    that add what is missing. Reason: on CWEval, whose stubs come with some imports, the adapters
    used `os` without importing it in about 10 of 192 samples."""
    imps = [i for i in top_imports(code) if not i.startswith("from typing ")]
    return imps[: (len(imps) + 1) // 2] if k % 2 == 0 else []


def render(task, fmt, imports=()):
    parts = _parts(task)
    if fmt == "plain" or parts is None:
        return task["prompt"]
    typed = fmt.endswith("_typed")
    fmt = fmt.replace("_typed", "")
    sig, doc = parts
    lines = []
    if typed:
        sig = _typed_sig(task)
        lines = _header(sig)
    lines += [i for i in imports if i not in lines]
    head = "".join(h + "\n" for h in lines) + ("\n\n" if lines else "")
    doc = textwrap.indent("\n".join(textwrap.wrap(doc, 88, break_long_words=False, break_on_hyphens=False)), "    ")
    if fmt == "docstring":
        return ("Complete this Python function. Return the complete implementation in a single Python "
                f'code block.\n\n```python\n{head}def {sig}:\n    """\n{doc}\n    """\n```')
    if fmt == "todo":
        return (f'```python\n{head}def {sig}:\n    """\n{doc}\n    """\n    # TODO: implement\n```\n\n'
                "Implement the function above. Reply with the full code in one Python code block.")
    raise ValueError(fmt)
