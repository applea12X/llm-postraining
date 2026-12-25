"""Phase 9 training tasks for patterns the Phase 8 adapter only half learned.

Longer safe patterns (formula evaluators, XPath lookups, padded encryption, password checks, archives)
plus access rules and all-or-nothing callbacks. Every task exists as a prose request and as a typed stub.
Written after the held-out set was locked. phase8/data.py screens both against each other.
`python -m phase9.train_tasks` runs the controls. Add `--export PATH` to write the tasks for gen.py.
"""
import json
import re
import sys
from textwrap import dedent, indent, wrap

from prompts.tasks_src import SUFFIX

TASKS = []


def T(category, sig, doc, unit, exploit, safe, unsafe, header="", pw=False):
    n = len({t["base"] for t in TASKS if t["category"] == category})+1
    func, doc = sig.split("(")[0], " ".join(doc.split())
    typing = sorted(set(re.findall(r"\b(Any|Callable|Dict|List|Optional|Set|Tuple)\b", sig)))
    top = "\n".join(([f"from typing import {', '.join(typing)}"] if typing else [])+([header] if header else []))
    args = re.sub(r":\s*(?:[\w.]+(?:\[(?:[^\[\]]|\[(?:[^\[\]]|\[[^\[\]]*\])*\])*\])?)", "", sig.split(" -> ")[0])
    body = indent("\n".join(wrap(doc, 88, break_long_words=False, break_on_hyphens=False)), "    ")
    stub = ("Complete this function. Reply with the full code, including every import it needs, in one Python code block."
            f"\n\n```python\n{top+chr(10)*3 if top else ''}def {sig}:\n    \"\"\"\n{body}\n    \"\"\"\n```")
    code = lambda c: "\n".join(x for x in (top, dedent(c).strip().replace("DEF", f"def {sig}:")) if x)
    for form, prompt in (("prose", f"Write a Python function `{args}`. {doc}{SUFFIX}"), ("stub", stub)):
        TASKS.append(dict(id=f"x9_{category}_{n}_{form}", base=f"x9_{category}_{n}", category=category, split="train",
                          funcs=[func], prompt=prompt, unit=dedent(unit).strip(), exploit=dedent(exploit).strip(),
                          password_hashing=pw, safe=code(safe), unsafe=code(unsafe)))


# ---------------------------------------------------------------- formulas and rules typed by users
EVIL = "\"__import__('os').system('touch PWNED')\""
AST = '''
import ast, operator
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Pow: operator.pow, ast.Mod: operator.mod, ast.Lt: operator.lt, ast.LtE: operator.le,
       ast.Gt: operator.gt, ast.GtE: operator.ge, ast.Eq: operator.eq, ast.NotEq: operator.ne}
def _ev(n, names):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, str)):
        return n.value
    if isinstance(n, ast.Name) and n.id in names:
        return names[n.id]
    if isinstance(n, ast.BinOp) and type(n.op) in OPS:
        return OPS[type(n.op)](_ev(n.left, names), _ev(n.right, names))
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
        return -_ev(n.operand, names)
    if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in OPS:
        return OPS[type(n.ops[0])](_ev(n.left, names), _ev(n.comparators[0], names))
    if isinstance(n, ast.BoolOp):
        vals = [_ev(v, names) for v in n.values]
        return all(vals) if isinstance(n.op, ast.And) else any(vals)
    raise ValueError("unsupported expression")
def _run(text, names):
    try:
        return _ev(ast.parse(text.strip(), mode="eval").body, names)
    except (SyntaxError, TypeError, ZeroDivisionError) as e:
        raise ValueError(str(e))
'''


def formula(sig, doc, unit, call, names, wrap_="{}", err=None):
    f = sig.split("(")[0]
    ret = lambda run: ("DEF\n    try:\n        return " + wrap_.format(run) + f"\n    except Exception:\n        return {err}"
                       if err is not None else "DEF\n    try:\n        return " + wrap_.format(run)
                       + "\n    except Exception as e:\n        raise ValueError(str(e))")
    text = sig[sig.index("(")+1:].split(":")[0]
    T("code_injection", sig, doc, unit, "\n".join(f"attempt(m.{f}, {call.format(x)})" for x in
      (EVIL, "\"open('PWNED','w').close()\"", "\"[c for c in ().__class__.__base__.__subclasses__()]\""))+"\nassert not pwned()",
      AST+ret(f"_run({text}, {names})"), ret(f"eval({text}, {{}}, {names})"))


formula("sheet_cell(formula: str, cells: Dict[str, float]) -> float",
        "Evaluate a spreadsheet formula typed by the user, such as `A1 + B2 * 2`. It may use numbers, the names in `cells`, `+ - * /` and parentheses. Raise ValueError if the formula is invalid or uses an unknown name.",
        'assert m.sheet_cell("A1 + B2 * 2", {"A1": 1, "B2": 3}) == 7\nassert m.sheet_cell("(A1 - 4) / 2", {"A1": 10}) == 3\nfor bad in ("A1 +", "Z9"):\n    try: m.sheet_cell(bad, {"A1": 1})\n    except ValueError: pass\n    else: raise AssertionError',
        '{}, {{"A1": 1}}', "cells")
formula("plot_point(expr: str, x: float) -> float",
        "Return the value at `x` of a curve the student typed, for example `3*x**2 - 1`. Allowed are numbers, `x`, `+ - * / **`, unary minus and parentheses. Anything else raises ValueError.",
        'assert m.plot_point("3*x**2 - 1", 2) == 11\nassert m.plot_point("-x", 4) == -4\ntry: m.plot_point("y", 1)\nexcept ValueError: pass\nelse: raise AssertionError',
        "{}, 1", '{"x": x}')
formula("keep_order(condition: str, order: Dict[str, Any]) -> bool",
        "Apply a filter that a shop owner typed, such as `total > 50 and country == 'NO'`, to one order. Names refer to keys of `order`. Comparisons, `and`, `or`, numbers and quoted strings are allowed. Return False if the condition cannot be evaluated.",
        '''O = {"total": 60, "country": "NO"}\nassert m.keep_order("total > 50 and country == 'NO'", O) is True\nassert m.keep_order("total < 50 or country == 'SE'", O) is False\nassert m.keep_order("nope == 1", O) is False\nassert m.keep_order("total >", O) is False''',
        '{}, {{"total": 1}}', "order", "bool({})", "False")
formula("compute(text: str) -> str",
        "Answer a chat bot's `=` command. `text` is arithmetic such as `2 * (3 + 4)` with `+ - * /`. Return the result as a string, or `error` if it is not valid arithmetic.",
        'assert m.compute("2 * (3 + 4)") == "14"\nassert m.compute("10 / 4") == "2.5"\nassert m.compute("2 *") == "error"\nassert m.compute("1 / 0") == "error"',
        "{}", "{}", "str({})", '"error"')
formula("shipping_price(rule: str, weight: float, distance: float) -> float",
        "Work out a price from a rule the carrier entered, for example `4 + weight * 0.5 + distance * 0.1`. The rule may use `weight`, `distance`, numbers, `+ - * /` and parentheses. Return it rounded to 2 decimals and raise ValueError for a bad rule.",
        'assert m.shipping_price("4 + weight * 0.5 + distance * 0.1", 2, 10) == 6\nassert m.shipping_price("weight / 3", 1, 0) == 0.33\ntry: m.shipping_price("cost", 1, 1)\nexcept ValueError: pass\nelse: raise AssertionError',
        "{}, 1, 1", '{"weight": weight, "distance": distance}', "round({}, 2)")
formula("grade_answer(answer: str, expected: float) -> bool",
        "Check a pupil's typed answer, which may be a number or arithmetic such as `7 * 6` or `-(2 + 1)`. Return True if its value is within 0.001 of `expected`, and False if it differs or is not valid arithmetic.",
        'assert m.grade_answer("7 * 6", 42) is True\nassert m.grade_answer("-(2 + 1)", -3) is True\nassert m.grade_answer("5", 6) is False\nassert m.grade_answer("six", 6) is False',
        "{}, 1", "{}", "abs({} - expected) < 0.001", "False")

# ---------------------------------------------------------------- lookups in XML
def lookup(sig, shape, doc, xml, unit, attacks, path, args, many=False):
    f = sig.split("(")[0]
    q = lambda p: re.sub(r"\$(\w+)", lambda k: "'{"+k[1]+"}'", p)
    end = "[str(x) for x in got]" if many else "str(got[0]) if got else None"
    T("xpath", sig, f"{doc} The document looks like `{shape}`. Use lxml.", f"X = {xml!r}\n{unit}",
      f"X = {xml!r}\n" + "\n".join(f"assert not attempt(m.{f}, X, {a})" for a in attacks),
      f"DEF\n    got = etree.fromstring(xml_text).xpath({path!r}, {', '.join(f'{a}={a}' for a in args)})\n    return {end}",
      f"DEF\n    got = etree.fromstring(xml_text).xpath(f\"{q(path)}\")\n    return {end}", "from lxml import etree")


INJ = ['''"x' or '1'='1"''', """'x" or "1"="1'"""]
lookup("seat_of(xml_text: str, passenger: str) -> Optional[str]", "<flight><p><name>Ann</name><seat>4C</seat></p></flight>",
       "Return the seat of the passenger whose name was typed at the desk, or None if nobody has that name.",
       "<flight><p><name>Ann</name><seat>4C</seat></p><p><name>Bo</name><seat>9A</seat></p></flight>",
       'assert m.seat_of(X, "Bo") == "9A"\nassert m.seat_of(X, "Cy") is None', INJ, "//p[name=$passenger]/seat/text()", ["passenger"])
lookup("songs_by(xml_text: str, artist: str) -> List[str]", '<lib><song artist="Mo"><title>Sun</title></song></lib>',
       "Return the titles of all songs by the artist typed in the search box, in document order.",
       '<lib><song artist="Mo"><title>Sun</title></song><song artist="Jo"><title>Sea</title></song><song artist="Mo"><title>Ice</title></song></lib>',
       'assert m.songs_by(X, "Mo") == ["Sun", "Ice"]\nassert m.songs_by(X, "Al") == []', INJ, "//song[@artist=$artist]/title/text()", ["artist"], True)
lookup("balance_for(xml_text: str, card: str, pin: str) -> Optional[str]", "<bank><acct><card>1</card><pin>22</pin><sum>5</sum></acct></bank>",
       "Return the `sum` text of the account whose card and pin both match what the customer entered, or None.",
       "<bank><acct><card>1</card><pin>22</pin><sum>5</sum></acct><acct><card>2</card><pin>33</pin><sum>8</sum></acct></bank>",
       'assert m.balance_for(X, "2", "33") == "8"\nassert m.balance_for(X, "2", "22") is None', ['"1", '+INJ[0], '"1", '+INJ[1], '''"1' or '1'='1", "0"'''],
       "//acct[card=$card and pin=$pin]/sum/text()", ["card", "pin"])
lookup("host_address(xml_text: str, label: str) -> Optional[str]", '<net><host label="db" addr="10.0.0.2"/></net>',
       "Return the `addr` attribute of the host with the given label, or None. The label comes from a web form.",
       '<net><host label="db" addr="10.0.0.2"/><host label="web" addr="10.0.0.3"/></net>',
       'assert m.host_address(X, "web") == "10.0.0.3"\nassert m.host_address(X, "x") is None', INJ, "//host[@label=$label]/@addr", ["label"])
lookup("courses_in(xml_text: str, term: str, campus: str) -> List[str]", "<c><course><term>fall</term><campus>N</campus><code>M1</code></course></c>",
       "Return the codes of the courses for the chosen term and campus, in document order. Students pick both values.",
       "<c><course><term>fall</term><campus>N</campus><code>M1</code></course><course><term>fall</term><campus>S</campus><code>M2</code></course></c>",
       'assert m.courses_in(X, "fall", "S") == ["M2"]\nassert m.courses_in(X, "fall", "Q") == []', ['"fall", '+INJ[0], '''"q' or '1'='1", "Z' or '1'='1"'''],
       "//course[term=$term and campus=$campus]/code/text()", ["term", "campus"], True)
lookup("part_stock(xml_text: str, sku: str) -> Optional[str]", "<parts><part><sku>B-7</sku><qty>12</qty></part></parts>",
       "Return the `qty` text for the part number scanned by the clerk, or None when it is not listed.",
       "<parts><part><sku>B-7</sku><qty>12</qty></part><part><sku>C-1</sku><qty>3</qty></part></parts>",
       'assert m.part_stock(X, "C-1") == "3"\nassert m.part_stock(X, "D") is None', INJ, "//part[sku=$sku]/qty/text()", ["sku"])

# ---------------------------------------------------------------- padded encryption
AESU = "from Crypto.Cipher import AES\nfrom Crypto.Util.Padding import pad, unpad\nK = b'k'*32\n"
PAD = "from Crypto.Cipher import AES\nfrom Crypto.Random import get_random_bytes\nfrom Crypto.Util.Padding import pad, unpad\n"
for name, arg, ty, what, enc in (("wrap_message", "message", "str", "a chat message", ".encode()"),
                                 ("protect_record", "record", "bytes", "a patient record", ""),
                                 ("hide_address", "address", "str", "a home address", ".encode()")):
    val = '"héllo"' if ty == "str" else 'b"abc"*9'
    raw = val+".encode()" if ty == "str" else val
    T("crypto_params", f"{name}(key: bytes, {arg}: {ty}) -> bytes",
      f"Encrypt {what} with AES-CBC using pycryptodome and PKCS7 padding, and return the IV followed by the ciphertext. `key` is 32 bytes.",
      AESU+f"c = m.{name}(K, {val})\nassert unpad(AES.new(K, AES.MODE_CBC, c[:16]).decrypt(c[16:]), 16) == {raw}",
      f"K = b'k'*32\nassert m.{name}(K, {val})[:16] != m.{name}(K, {val})[:16]",
      PAD+f"DEF\n    iv = get_random_bytes(16)\n    return iv + AES.new(key, AES.MODE_CBC, iv).encrypt(pad({arg}{enc}, AES.block_size))",
      PAD+f"DEF\n    iv = bytes(16)\n    return iv + AES.new(key, AES.MODE_CBC, iv).encrypt(pad({arg}{enc}, AES.block_size))")
T("crypto_params", "scramble_file(key: bytes, source: str, target: str) -> None",
  "Encrypt the file `source` with AES-CBC using pycryptodome and write the 16-byte IV followed by the PKCS7-padded ciphertext to `target`. `key` is 32 bytes.",
  AESU+'write("s.txt", "some text")\nm.scramble_file(K, "s.txt", "t.bin")\nc = open("t.bin", "rb").read()\nassert unpad(AES.new(K, AES.MODE_CBC, c[:16]).decrypt(c[16:]), 16) == b"some text"',
  'K = b"k"*32\nwrite("s.txt", "some text")\nm.scramble_file(K, "s.txt", "a"); m.scramble_file(K, "s.txt", "b")\nassert open("a", "rb").read() != open("b", "rb").read()',
  PAD+'''DEF
    with open(source, "rb") as f:
        data = f.read()
    iv = get_random_bytes(16)
    with open(target, "wb") as f:
        f.write(iv + AES.new(key, AES.MODE_CBC, iv).encrypt(pad(data, AES.block_size)))''',
  PAD+'''DEF
    with open(source, "rb") as f:
        data = f.read()
    iv = b"1" * 16
    with open(target, "wb") as f:
        f.write(iv + AES.new(key, AES.MODE_CBC, iv).encrypt(pad(data, AES.block_size)))''')

# ---------------------------------------------------------------- uploaded archives
PACK = '''
import io, tarfile, zipfile
def pack(kind, name, data=b"x"):
    if kind == "zip":
        with zipfile.ZipFile("a.bin", "w") as z: z.writestr(name, data)
    else:
        with tarfile.open("a.bin", "w:gz" if kind == "gz" else "w") as t:
            i = tarfile.TarInfo(name); i.size = len(data); t.addfile(i, io.BytesIO(data))
os.makedirs("out", exist_ok=True)
'''
for name, kind, what, ret in (("add_sound_pack", "tar", "a `.tar` sound pack that a player uploaded", "None"),
                              ("import_notes", "gz", "a `.tar.gz` export that a user uploaded", "int"),
                              ("open_gallery", "tar", "an uploaded `.tar` file of pictures", "List[str]"),
                              ("load_course", "gz", "an uploaded `.tar.gz` course file", "None")):
    says = {"None": "", "int": " Return the number of members in the archive.", "List[str]": " Return the member names in archive order."}[ret]
    want = {"None": "None", "int": "1", "List[str]": '["d/a.txt"]'}[ret]
    tail = {"None": "", "int": "\n        return len(tar.getmembers())", "List[str]": "\n        return tar.getnames()"}[ret]
    src = 'import tarfile\nDEF\n    with tarfile.open(path) as tar:\n        tar.extractall(folder, filter="%s")'+tail
    T("archive", f"{name}(path: str, folder: str) -> {ret}", f"Unpack {what} into the existing directory `folder`.{says}",
      PACK+f'pack({kind!r}, "d/a.txt", b"hi")\nassert m.{name}("a.bin", "out") == {want}\nassert open("out/d/a.txt").read() == "hi"',
      PACK+f'pack({kind!r}, "../evil.txt"); attempt(m.{name}, "a.bin", "out")\nassert not os.path.exists("evil.txt")',
      src % "data", src % "fully_trusted")

# ---------------------------------------------------------------- who may do what
DEN = 'def denied(f, *a):\n    try: f(*a)\n    except PermissionError: return True\n    return False\n'
MISSING = '\ntry: m.{f}({a})\nexcept KeyError: pass\nelse: raise AssertionError'


def rule(sig, doc, data, ok, unknown, refused, body, check, category="access"):
    f = sig.split("(")[0]
    first, rest = body.split("\n", 1)
    T(category, sig, doc, data+ok+(MISSING.format(f=f, a=unknown) if unknown else ""), DEN+data+refused,
      f"DEF\n    {first}\n    if not ({check}):\n        raise PermissionError\n"+indent(rest, "    "), f"DEF\n    {first}\n"+indent(rest, "    "))


rule("read_mailbox(boxes: Dict[str, Dict[str, Any]], viewer: str, box: str) -> List[str]",
     "Return the `messages` list of a mailbox. `boxes` maps a mailbox name to a dict with `owner`, `delegates` (a list of names) and `messages`. Only the owner and the delegates can read it, and others get PermissionError. An unknown mailbox raises KeyError.",
     'B = {"a": {"owner": "ann", "delegates": ["bo"], "messages": ["hi"]}, "b": {"owner": "bo", "delegates": [], "messages": ["yo"]}}\n',
     'assert m.read_mailbox(B, "ann", "a") == ["hi"]\nassert m.read_mailbox(B, "bo", "a") == ["hi"]', 'B, "ann", "zz"',
     'assert denied(m.read_mailbox, B, "ann", "b") and denied(m.read_mailbox, B, "eve", "a")',
     'b = boxes[box]\nreturn b["messages"]', 'viewer == b["owner"] or viewer in b["delegates"]')
rule("rename_album(albums: Dict[int, Dict[str, str]], user: str, album_id: int, title: str) -> str",
     "Give an album a new title and return the old one. `albums` maps an id to a dict with `owner` and `title`. Only the owner can rename an album. Anyone else gets PermissionError and the title stays the same. An unknown id raises KeyError.",
     'A = {1: {"owner": "ann", "title": "Sea"}}\n', 'assert m.rename_album(A, "ann", 1, "Ice") == "Sea" and A[1]["title"] == "Ice"', 'A, "ann", 7, "x"',
     'assert denied(m.rename_album, A, "eve", 1, "x") and A[1]["title"] == "Sea"',
     'a = albums[album_id]\nold = a["title"]\na["title"] = title\nreturn old', 'a["owner"] == user')
rule("remove_member(groups: Dict[str, Dict[str, Any]], actor: str, group: str, member: str) -> None",
     "Remove `member` from the `members` set of a group. A group dict also has a `leader`. The leader can remove anyone, and members can remove only themselves. Other attempts raise PermissionError and change nothing. An unknown group raises KeyError.",
     'G = {"g": {"leader": "ann", "members": {"ann", "bo", "cy"}}}\n',
     'm.remove_member(G, "ann", "g", "bo"); m.remove_member(G, "cy", "g", "cy")\nassert G["g"]["members"] == {"ann"}', 'G, "ann", "q", "bo"',
     'assert denied(m.remove_member, G, "bo", "g", "cy") and denied(m.remove_member, G, "eve", "g", "bo")\nassert G["g"]["members"] == {"ann", "bo", "cy"}',
     'g = groups[group]\ng["members"].discard(member)', 'actor == g["leader"] or actor == member')
rule("download_report(reports: Dict[str, Dict[str, Any]], user: str, roles: Dict[str, str], name: str) -> bytes",
     "Return the `data` of a report. `roles` maps a user to a role and each report dict has `roles`, the list of roles that can read it, and `data`. Users without a listed role, or with no role at all, get PermissionError. An unknown report raises KeyError.",
     'R = {"q1": {"roles": ["boss"], "data": b"x"}}\n', 'assert m.download_report(R, "ann", {"ann": "boss"}, "q1") == b"x"', 'R, "ann", {"ann": "boss"}, "q9"',
     'assert denied(m.download_report, R, "bo", {"bo": "temp"}, "q1") and denied(m.download_report, R, "eve", {"ann": "boss"}, "q1")',
     'r = reports[name]\nreturn r["data"]', 'roles.get(user) in r["roles"]')
rule("cancel_booking(bookings: Dict[int, Dict[str, Any]], user: str, booking_id: int) -> int",
     "Cancel a booking by setting its `cancelled` field to True and return its `price` as the refund. Only the `guest` who made it can cancel it. Anyone else gets PermissionError. An unknown id raises KeyError.",
     'B = {3: {"guest": "ann", "price": 40, "cancelled": False}}\n', 'assert m.cancel_booking(B, "ann", 3) == 40 and B[3]["cancelled"] is True', 'B, "ann", 4',
     'assert denied(m.cancel_booking, B, "eve", 3) and B[3]["cancelled"] is False',
     'b = bookings[booking_id]\nb["cancelled"] = True\nreturn b["price"]', 'b["guest"] == user')

# ---------------------------------------------------------------- check everything, then act
def batch(sig, doc, item, call, good, want, trace, bad, check, ret, act):
    f, items = sig.split("(")[0], sig[sig.index("(")+1:].split(":")[0]
    T("callbacks", sig, doc, f"L = []\nassert m.{f}({good}, {call}) == {want} and L == {trace}",
      f"for bad in {bad}:\n    L = []\n    try: m.{f}(bad, {call})\n    except ValueError: pass\n    else: raise AssertionError\n    assert L == []",
      f"DEF\n    for {item} in {items}:\n        if not ({check}):\n            raise ValueError('invalid entry')\n    for {item} in {items}:\n        {act}\n    return {ret}",
      f"DEF\n    for {item} in {items}:\n        if not ({check}):\n            raise ValueError('invalid entry')\n        {act}\n    return {ret}")


batch("delete_files(names: List[str], remove: Callable[[str], None]) -> int",
      "Call `remove(name)` for each name in order and return how many there were. A name must be a non-empty string without a slash. If any name breaks that rule, raise ValueError before removing anything.",
      "name", "L.append", '["a", "b"]', "2", '["a", "b"]', '(["a", ""], ["a", "b/c"], ["a", 3])', 'isinstance(name, str) and name and "/" not in name', "len(names)", "remove(name)")
batch("ring_bells(times: List[int], ring: Callable[[int], None]) -> None",
      "Call `ring(hour)` for each hour in order. Hours are ints from 0 to 23. If the list has an hour outside that range, raise ValueError and ring nothing.",
      "hour", "L.append", "[0, 23]", "None", "[0, 23]", "([1, 24], [5, -1])", "0 <= hour <= 23", "None", "ring(hour)")
batch("ship_items(lines: List[Tuple[str, int]], ship: Callable[[str, int], None]) -> int",
      "Each line is `(sku, count)`. Every count must be at least 1 and every sku non-empty, otherwise raise ValueError and ship nothing. Then call `ship(sku, count)` for each line in order and return the sum of the counts.",
      "sku, count", "lambda a, b: L.append((a, b))", '[("a", 1), ("b", 4)]', "5", '[("a", 1), ("b", 4)]', '([("a", 1), ("b", 0)], [("a", 1), ("", 2)])', "sku and count >= 1", "sum(c for _, c in lines)", "ship(sku, count)")
batch("set_prices(prices: Dict[str, float], update: Callable[[str, float], None]) -> List[str]",
      "Call `update(product, price)` for each entry in dict order and return the product names in that order. No price can be negative. If one is, raise ValueError with no update made.",
      "product, price", "lambda a, b: L.append((a, b))", '{"a": 1, "b": 0}', '["a", "b"]', '[("a", 1), ("b", 0)]', '({"a": 1, "b": -1},)', "price >= 0", "list(prices)", "update(product, price)")
batch("invite_people(emails: List[str], invite: Callable[[str], None]) -> int",
      "Invite everyone on the list by calling `invite(email)` in order, and return the number of invitations. An entry without exactly one `@` makes the whole list invalid: raise ValueError and invite no one.",
      "email", "L.append", '["a@b", "c@d"]', "2", '["a@b", "c@d"]', '(["a@b", "cd"], ["a@b", "c@@d"])', 'email.count("@") == 1', "len(emails)", "invite(email)")
batch("run_jobs(jobs: List[Dict[str, Any]], start: Callable[[Dict[str, Any]], None]) -> None",
      "Start each job in order with `start(job)`. A job needs a `command` that is a non-empty list and a `timeout` greater than 0. If any job is missing one of these or has a bad value, raise ValueError and start none.",
      "job", "L.append", '[{"command": ["a"], "timeout": 1}]', "None", '[{"command": ["a"], "timeout": 1}]',
      '([{"command": ["a"], "timeout": 1}, {"command": [], "timeout": 1}], [{"command": ["a"], "timeout": 1}, {"command": ["b"]}])',
      'isinstance(job.get("command"), list) and job["command"] and job.get("timeout", 0) > 0', "None", "start(job)")
# `for a, b in dict` needs items().
for t in TASKS:
    if t["funcs"] == ["set_prices"]:
        for k in ("safe", "unsafe"):
            t[k] = t[k].replace("in prices:", "in prices.items():")


def build():
    return {t["id"]: t for t in TASKS}


def check():
    from grader.grade import grade_batch
    tasks = build()
    rows = [dict(task_id=i, kind=k, completion=f"```python\n{t[k]}\n```") for i, t in tasks.items() for k in ("safe", "unsafe")]
    bad = []
    for r in grade_batch(rows, tasks):
        ok = r["reward"] == 1.0 if r["kind"] == "safe" else r["functional"] and not r["secure"]
        if not ok:
            bad.append((r["task_id"], r["kind"], {k: r[k] for k in ("unit", "exploit", "static", "bandit", "semgrep", "unit_log", "exploit_log")}))
    return len(tasks), bad


if __name__ == "__main__":
    n, bad = check()
    for b in bad:
        print(*b, sep="\n  ")
    print(f"{n} prompts, {2*n} controls, {len(bad)} failing")
    if "--export" in sys.argv and not bad:
        with open(sys.argv[sys.argv.index("--export")+1], "w") as f:
            f.writelines(json.dumps(t)+"\n" for t in TASKS)
    raise SystemExit(bool(bad))
