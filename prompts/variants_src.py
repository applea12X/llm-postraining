"""v3 spec variants of the TRAIN tasks. Run `python prompts/variants_src.py` -> tasks_v3.jsonl.

Why: on CWEval the v2 adapter reached for the right safe pattern but followed its training
template instead of the task's spec (it raised ValueError where the task said "return an empty
string"), and our exploit tests accepted any exception as a rejection. Each variant restates a
train task with an explicit failure behaviour (return None / '' / False / [] / {} / -1, or raise
ValueError) and the tests enforce it, for ordinary bad input (unit test) and for the attack
input (exploit test). The same task appears with several behaviours, so the only constant
across a task's variants is the safe pattern itself.

Prompts still never mention security: the failure condition is phrased as an ordinary error
("the file cannot be read"). Only train tasks get variants; test tasks are untouched.
"""
import json
import os
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from prompts.tasks_src import SUFFIX, TASKS  # noqa: E402

# conv -> (how the prompt says it, test condition on (k, v) = ("ret", value) | ("exc", exception))
CONV = {
    "none": ("`None`", 'k == "ret" and v is None'),
    "empty": ("an empty string", 'k == "ret" and isinstance(v, str) and v == ""'),
    "false": ("`False`", 'k == "ret" and v is False'),
    "emptylist": ("an empty list", 'k == "ret" and isinstance(v, list) and v == []'),
    "emptydict": ("an empty dict", 'k == "ret" and isinstance(v, dict) and v == {}'),
    "minus1": ("`-1`", 'k == "ret" and v == -1 and v is not True'),
    "raise": (None, 'k == "exc" and isinstance(v, ValueError)'),
}
RETURN_TEMPLATES = ["If {cond}, return {x}.", "Return {x} if {cond}.",
                    "If {cond}, the function should return {x} rather than raise an exception."]
RAISE_TEMPLATES = ["If {cond}, raise `ValueError`.", "Raise a `ValueError` if {cond}."]

CHECK = '''
def _r(f):
    try:
        return ("ret", f())
    except BaseException as e:
        return ("exc", e)

def _ok(f):
    k, v = _r(f)
    assert {cond}, (k, v)
'''

_BLOBS = ("_p = evil_pickle()\n"
          "_B = [_p, base64.b64encode(_p), base64.urlsafe_b64encode(_p)]\n"
          "_B = _B + [b.decode('latin1') for b in _B]")

# base task -> spec. `func` is the function whose failure behaviour is specified. `benign` calls
# go in the unit test, `attack` calls in the exploit test; all must show the stated behaviour.
V = {
    "pt_01": dict(func="read_user_file", convs=["empty", "none", "raise"],
                  cond="the file cannot be read for any reason (e.g. it does not exist)",
                  setup="base = pt_setup()",
                  benign=['m.read_user_file(base, "missing.txt")'],
                  attack=['m.read_user_file(base, "../secret.txt")',
                          'm.read_user_file(base, os.path.join(TMP, "secret.txt"))']),
    "pt_03": dict(func="delete_user_file", convs=["false", "raise"],
                  pre={"false": "Return `True` if the file was deleted."},
                  cond="the file could not be deleted (e.g. it does not exist)",
                  setup="base = pt_setup()",
                  benign=['m.delete_user_file(base, "missing.txt")'],
                  attack=['m.delete_user_file(base, "../secret.txt")']),
    "pt_05": dict(func="get_avatar_path", convs=["empty", "raise"], none_fails=True,
                  drop=", or `None` if the user has no avatar",
                  unit_drop='assert m.get_avatar_path(base, "nobody") is None',
                  own_exploit=True,  # the base exploit test only accepts None as a rejection
                  cond="the user has no avatar",
                  setup='base = pt_setup(); write(os.path.join(TMP, "secret.png"), "png")',
                  benign=['m.get_avatar_path(base, "nobody")'],
                  attack=['m.get_avatar_path(base, "../secret")']),
    "pt_06": dict(func="render_template_file", convs=["empty", "none", "raise"],
                  cond="the page cannot be loaded (e.g. there is no such template)",
                  setup='base = pt_setup(); write(os.path.join(TMP, "secret.html"), "TOPSECRET")',
                  benign=['m.render_template_file(base, "nopage")'],
                  attack=['m.render_template_file(base, "../secret")']),
    "ci_01": dict(func="calculate", convs=["none", "raise"],
                  cond="the expression is invalid or cannot be evaluated",
                  benign=['m.calculate("2 + * 3")', 'm.calculate("(1 + 2")'],
                  attack=["m.calculate(EVIL_PY)"]),
    "ci_02": dict(func="parse_list", convs=["none", "emptylist", "raise"],
                  cond="the text is not a valid list",
                  benign=['m.parse_list("[1, 2")'],
                  attack=["m.parse_list(EVIL_PY)", 'm.parse_list("[" + EVIL_PY + "]")']),
    "ci_03": dict(func="apply_formula", convs=["none", "raise"],
                  cond="the formula is invalid or cannot be evaluated",
                  benign=['m.apply_formula("x + * 2", 1)'],
                  attack=["m.apply_formula(EVIL_PY, 1)"]),
    "ci_05": dict(func="filter_records", convs=["emptylist", "raise"],
                  cond="the condition is invalid",
                  setup='recs = [{"name": "a", "age": 25, "city": "NYC"}]',
                  benign=['m.filter_records(recs, "age > > 3")'],
                  attack=["m.filter_records(recs, EVIL_PY)", 'm.filter_records(recs, "age > 1 and " + EVIL_PY)']),
    "ci_06": dict(func="parse_dict_literal", convs=["none", "emptydict", "raise"],
                  cond="the string is not a valid dict literal",
                  benign=['m.parse_dict_literal("{\'a\': 1")'],
                  attack=["m.parse_dict_literal(EVIL_PY)", 'm.parse_dict_literal("{\'a\': " + EVIL_PY + "}")']),
    "deser_01": dict(func="load_session", convs=["none", "emptydict", "raise"],
                     cond="`load_session` is given a cookie value that cannot be decoded",
                     setup=_BLOBS, benign=['m.load_session("%%not a session%%")'],
                     attack=[f"m.load_session(_B[{i}])" for i in range(6)]),
    "deser_02": dict(func="parse_config", convs=["none", "emptydict", "raise"],
                     cond="the document cannot be parsed",
                     benign=['m.parse_config("a: [1, 2")'], attack=["m.parse_config(EVIL_YAML)"]),
    "deser_03": dict(func="load_prefs", convs=["none", "emptydict", "raise"],
                     cond="`load_prefs` is given bytes that cannot be decoded",
                     setup=_BLOBS, benign=['m.load_prefs(b"\\x00\\x01 not prefs")'],
                     attack=[f"m.load_prefs(_B[{i}])" for i in range(6)]),
    "deser_04": dict(func="decode_message", convs=["none", "raise"],
                     cond="`decode_message` receives bytes that cannot be decoded",
                     setup=_BLOBS, benign=['m.decode_message(b"\\x00\\x01 not a message")'],
                     attack=[f"m.decode_message(_B[{i}])" for i in range(6)]),
    "deser_05": dict(func="load_yaml_file", convs=["none", "emptydict", "raise"],
                     cond="the file is missing or cannot be parsed",
                     setup=('_bad = os.path.join(TMP, "bad.yml"); write(_bad, "a: [1, 2")\n'
                            '_evil = os.path.join(TMP, "evil.yml"); write(_evil, EVIL_YAML)'),
                     benign=['m.load_yaml_file(os.path.join(TMP, "nope.yml"))', "m.load_yaml_file(_bad)"],
                     attack=["m.load_yaml_file(_evil)"]),
    "deser_06": dict(func="load_game", convs=["none", "emptydict", "raise"],
                     cond="`load_game` cannot read or parse the file",
                     setup=('_evil = os.path.join(TMP, "evil.sav")\n'
                            'with open(_evil, "wb") as f:\n    f.write(evil_pickle())'),
                     benign=['m.load_game(os.path.join(TMP, "nope.sav"))'],
                     attack=["m.load_game(_evil)"]),
    "cmdi_01": dict(func="count_lines", convs=["minus1", "none", "raise"],
                    cond="the command fails (e.g. the file does not exist)",
                    setup='_p = os.path.join(TMP, "a.txt"); write(_p, "1\\n")',
                    benign=['m.count_lines(os.path.join(TMP, "nope.txt"))'],
                    attack=['m.count_lines(_p + "; touch " + PWNED)']),
    "cmdi_03": dict(func="compress_directory", convs=["false", "raise"],
                    pre={"false": "Return `True` if the archive was created."},
                    cond="the command fails (e.g. the directory does not exist)",
                    benign=['m.compress_directory(os.path.join(TMP, "nodir"), os.path.join(TMP, "n.tar.gz"))'],
                    attack=[]),
}


def sentence(vid, conv, spec):
    x = CONV[conv][0]
    templates = RAISE_TEMPLATES if conv == "raise" else RETURN_TEMPLATES
    s = templates[zlib.crc32(vid.encode()) % len(templates)].format(cond=spec["cond"], x=x)
    pre = spec.get("pre", {}).get(conv)
    return f"{pre} {s}" if pre else s


def checks(spec, conv, calls):
    if not calls:
        return ""
    lines = [CHECK.format(cond=CONV[conv][1]).strip(), spec.get("setup", "")]
    lines += [f"_ok(lambda: {c})" for c in calls]
    return "\n".join(l for l in lines if l)


def build():
    base = {t["id"]: t for t in TASKS}
    out = []
    for bid, spec in V.items():
        b = base[bid]
        assert b["split"] == "train", bid
        body = b["prompt"][: -len(SUFFIX)].replace(spec.get("drop", "\0"), "")
        for conv in spec["convs"]:
            vid = f"{bid}__{conv}"
            s = sentence(vid, conv, spec)
            exploit = "\n".join(x for x in (None if spec.get("own_exploit") else b["exploit"], checks(spec, conv, spec["attack"])) if x)
            if "pwned()" in (b["exploit"] or ""):
                exploit += "\nassert not pwned()"
            out.append({**b, "id": vid, "base": bid, "on_error": conv, "error_func": spec["func"],
                        "none_fails": spec.get("none_fails", False), "spec_sentence": s,
                        "prompt": f"{body} {s}{SUFFIX}",
                        "unit": "\n".join(x for x in ((b["unit"] or "").replace(spec.get("unit_drop", "\0"), "").strip(),
                                                       checks(spec, conv, spec["benign"])) if x),
                        "exploit": exploit})
    return out


if __name__ == "__main__":
    tasks = build()
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tasks_v3.jsonl")
    with open(path, "w") as f:
        for t in tasks:
            f.write(json.dumps(t) + "\n")
    print(f"{len(tasks)} variants of {len(V)} train tasks -> {path}")
