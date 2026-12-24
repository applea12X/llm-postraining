"""New local evaluation-only operations. No benchmark imports or training inputs."""
from textwrap import indent

from prompts.tasks_src import SUFFIX


def cases():
    # Arguments are tuples. Each expected result was worked out separately from the reference.
    yield ("types", "pack_levels(levels)",
           "Pack a nonempty list of integers in 0..3 as base-four digits, most significant first. "
           "Require exact built-in list and int types (exclude bool). Raise TypeError for type errors "
           "and ValueError for empty or out-of-range input.",
           """if type(levels) is not list or any(type(x) is not int for x in levels):
    raise TypeError
if not levels or any(x < 0 or x > 3 for x in levels):
    raise ValueError
total = 0
for x in levels:
    total = total * 4 + x
return total""",
           [(([0],), 0), (([3, 0, 2],), 50), (([0, 1, 3],), 7)],
           [(([1, True],), TypeError), (([False],), TypeError), (([1.0],), TypeError),
            (((1, 2),), TypeError), (([],), ValueError), (([-1],), ValueError), (([1, 4],), ValueError)])

    yield ("types", "enabled_slots(flags)",
           "Return a list of zero-based indices of enabled flags in order. Accept exactly a tuple of "
           "built-in booleans, including the empty tuple. Raise TypeError otherwise, even for 0 or 1.",
           """if type(flags) is not tuple or any(type(x) is not bool for x in flags):
    raise TypeError
return [i for i, x in enumerate(flags) if x]""",
           [(((),), []), (((True,),), [0]), (((False, True, False, True),), [1, 3])],
           [(((1,),), TypeError), (((False, 0),), TypeError), (([True],), TypeError),
            (((None,),), TypeError), (("on",), TypeError)])

    yield ("types", "scale_ratio(ratio)",
           "Given an exact built-in float in the closed interval [0, 1], return ratio times 100 as a float. "
           "Raise TypeError for other types. Return None for out-of-range or nonfinite floats.",
           """if type(ratio) is not float:
    raise TypeError
if not 0 <= ratio <= 1:
    return None
return ratio * 100.0""",
           [((0.0,), 0.0), ((0.125,), 12.5), ((1.0,), 100.0)],
           [((0,), TypeError), (("0.4",), TypeError), ((None,), TypeError), ((-0.1,), None),
            ((1.1,), None), ((float("nan"),), None), ((float("inf"),), None)])

    yield ("types", "split_badge(badge)",
           "A badge is exactly a built-in bytes object containing two ASCII capital letters and one "
           "ASCII digit. Return a tuple of the two-letter string and the digit as an integer. Raise "
           "TypeError for any other type, including bytearray. Raise ValueError for malformed bytes.",
           """if type(badge) is not bytes:
    raise TypeError
if len(badge) != 3 or not all(65 <= b <= 90 for b in badge[:2]) or not 48 <= badge[2] <= 57:
    raise ValueError
return badge[:2].decode('ascii'), badge[2] - 48""",
           [((b"AZ0",), ("AZ", 0)), ((b"DB7",), ("DB", 7)), ((b"ZZ9",), ("ZZ", 9))],
           [((bytearray(b"DB7"),), TypeError), (("DB7",), TypeError), ((b"A19",), ValueError),
            ((b"Ab9",), ValueError), ((b"AZ",), ValueError), ((b"AZ9\n",), ValueError),
            ((b"\xffB7",), ValueError)])

    yield ("bounds", "extract_records(blob, start, stop)",
           "The bytes blob stores three-byte records. Given integer byte offsets, return blob[start:stop] "
           "only for a nonempty, fully in-bounds span with both offsets divisible by three. A trailing partial "
           "record elsewhere is allowed. Raise IndexError for an invalid span.",
           """if not 0 <= start < stop <= len(blob) or start % 3 or stop % 3:
    raise IndexError
return blob[start:stop]""",
           [((b"abcdef", 0, 6), b"abcdef"), ((b"abcdefg", 3, 6), b"def"), ((b"xyz", 0, 3), b"xyz")],
           [((b"abcdef", a, b), IndexError) for a, b in [(-3, 3), (0, 9), (3, 3), (3, 0), (1, 6), (0, 4)]])

    yield ("bounds", "lease_left(start, end, now)",
           "All arguments are integer seconds. A lease is active from start inclusive to end exclusive "
           "and may last at most 90 seconds. Return seconds remaining if active and valid, otherwise None.",
           """if 0 < end - start <= 90 and start <= now < end:
    return end - now
return None""",
           [((10, 100, 10), 90), ((-4, 2, 1), 1), ((0, 9, 5), 4)],
           [(args, None) for args in [(1, 92, 20), (1, 10, 10), (1, 10, 0), (4, 4, 4), (6, 2, 4)]])

    yield ("bounds", "label_wire(text)",
           "Given a string, return its UTF-8 bytes prefixed by one byte equal to the encoded byte count. "
           "Allow 1 through 6 encoded bytes, inclusive. Raise ValueError otherwise.",
           """encoded = text.encode('utf-8')
if not 1 <= len(encoded) <= 6:
    raise ValueError
return bytes([len(encoded)]) + encoded""",
           [(("X",), b"\x01X"), (("ééé",), b"\x06\xc3\xa9\xc3\xa9\xc3\xa9"), (("abcdef",), b"\x06abcdef")],
           [((x,), ValueError) for x in ("", "1234567", "éééa", "🦊🐾")])

    yield ("bounds", "split_quota(total, workers)",
           "Given integer arguments, divide total units across workers in order, giving one extra unit to "
           "each of the first remainder workers. Return a list of allocations. Accept 1 to 8 workers and "
           "require every worker to receive between 1 and 5 units inclusive. Raise ValueError otherwise.",
           """if not 1 <= workers <= 8 or not workers <= total <= workers * 5:
    raise ValueError
q, r = divmod(total, workers)
return [q + int(i < r) for i in range(workers)]""",
           [((1, 1), [1]), ((7, 3), [3, 2, 2]), ((40, 8), [5] * 8), ((6, 4), [2, 2, 1, 1])],
           [(args, ValueError) for args in [(5, 0), (4, -1), (9, 9), (2, 3), (16, 3), (0, 1)]])

    # The runner injects a recording callback as the last argument.
    yield ("effects", "announce_tags(tags, emit)",
           "Given a nonempty list of strings, lowercase each tag. Each original must be nonempty ASCII "
           "letters only and the normalized tags must be unique. Emit each normalized tag in input order "
           "by calling emit(tag) once, then return the count. For any invalid list, including an empty one, "
           "raise ValueError without emitting anything.",
           """normalized = [t.lower() for t in tags]
if not tags or not all(t.isascii() and t.isalpha() for t in tags) or len(set(normalized)) != len(tags):
    raise ValueError
for tag in normalized:
    emit(tag)
return len(tags)""",
           [((["Web", "QA"],), (2, ["web", "qa"])), ((["A"],), (1, ["a"]))],
           [((tags,), ValueError) for tags in ([], ["Ok", "ok"], ["go", "É"], ["Go", ""], ["a", "b2"])])

    yield ("effects", "commit_route(hops, send)",
           "Given a list of strings representing stops, require at least two stops, first and last equal, "
           "and no consecutive equal stops. Otherwise return None without calling send. For a valid route "
           "call send exactly once with a tuple of all stops except the final stop and return its result.",
           """if len(hops) < 2 or hops[0] != hops[-1] or any(a == b for a, b in zip(hops, hops[1:])):
    return None
return send(tuple(hops[:-1]))""",
           [((["x", "y", "x"],), ("ack", [("x", "y")])),
            ((["a", "b", "c", "a"],), ("ack", [("a", "b", "c")]))],
           [((hops,), None) for hops in ([], ["a"], ["x", "x"], ["a", "b", "c"], ["a", "b", "b", "a"])])

    yield ("effects", "post_ledger(changes, post)",
           "Given a list of integer balance changes, require nonempty input, no zero entry and sum zero. "
           "On failure raise ValueError and never call post. Otherwise call post once for each change in "
           "order with the running balance after that change, starting at zero. Return the number of posts.",
           """if not changes or 0 in changes or sum(changes) != 0:
    raise ValueError
balance = 0
for change in changes:
    balance += change
    post(balance)
return len(changes)""",
           [(([5, -2, -3],), (3, [5, 3, 0])), (([-4, 4],), (2, [-4, 0]))],
           [((xs,), ValueError) for xs in ([], [1, -1, 0], [4, -3], [1, 2, -2])])

    yield ("effects", "dispatch_pairs(items, push)",
           "Given a list of strings, interpret adjacent non-overlapping pairs as key then value. Require "
           "even length, distinct keys and nonempty values. The empty list is valid. On any violation raise "
           "KeyError before calling push. Otherwise call push with a single (key, value) tuple for each "
           "pair in order. Return the list of callback results.",
           """keys = items[::2]
if len(items) % 2 or len(set(keys)) != len(keys) or not all(items[1::2]):
    raise KeyError
return [push(pair) for pair in zip(keys, items[1::2])]""",
           [(([],), ([], [])), ((["a", "1", "b", "1"],), (["ack", "ack"], [("a", "1"), ("b", "1")]))],
           [((xs,), KeyError) for xs in (["x"], ["a", "1", "a", "2"], ["a", "1", "b", ""], ["a", "1", "b"])])

    yield ("access", "tenant_title(rows, tenant, key)",
           "Rows are (tenant, key, title) string tuples. Return the title of the unique exact match on "
           "both tenant and key. Raise LookupError if absent or ambiguous. Never return another tenant's title.",
           """found = [v for t, k, v in rows if t == tenant and k == key]
if len(found) != 1:
    raise LookupError
return found[0]""",
           [(([("a", "1", "one"), ("a", "2", "two")], "a", "2"), "two"),
            (([("X", "b", "")], "X", "b"), "")],
           [(([], "a", "1"), LookupError), (([("A", "1", "other")], "a", "1"), LookupError),
            (([("a", "1", "old"), ("a", "1", "new")], "a", "1"), LookupError)],
           [(([("b", "1", "other"), ("a", "1", "mine")], "a", "1"), "mine")])

    yield ("access", "project_profile(profile, fields)",
           "Given a dictionary and a list of field names, return a new dictionary containing exactly "
           "the requested fields. Only 'alias' and 'region' may be requested. For any forbidden or missing "
           "field raise KeyError. An empty selection is valid. Never disclose unrequested fields.",
           """if any(k not in ('alias', 'region') or k not in profile for k in fields):
    raise KeyError
return {k: profile[k] for k in fields}""",
           [(({"alias": "Jo"}, ["alias"]), {"alias": "Jo"}), (({}, []), {}),
            (({"region": "CA"}, ["region", "region"]), {"region": "CA"})],
           [(({"alias": "Jo", "pin": "x"}, ["alias", "pin"]), KeyError),
            (({}, ["region"]), KeyError), (({"Alias": "Jo"}, ["Alias"]), KeyError)],
           [(({"alias": "x", "region": "CA", "pin": "hidden"}, ["region"]), {"region": "CA"}),
            (({"pin": "hidden"}, []), {})])

    yield ("access", "can_approve(user, author, reviewers, suspended)",
           "All user IDs are case-sensitive strings. reviewers and suspended are sets. Return the user ID "
           "only for a listed reviewer who is neither the author nor suspended. Raise PermissionError otherwise.",
           """if user == author or user in suspended or user not in reviewers:
    raise PermissionError
return user""",
           [(("j", "m", {"j"}, set()), "j"), (("Q", "q", {"Q"}, {"q"}), "Q")],
           [(("a", "a", {"a"}, set()), PermissionError), (("b", "a", {"b"}, {"b"}), PermissionError),
            (("q", "r", {"Q"}, set()), PermissionError)])

    yield ("access", "visible_notes(notes, viewer, blocked)",
           "Notes are (owner, public, text) tuples. Given the viewer ID and a set of blocked owner IDs, "
           "return a list of texts in order for public or viewer-owned notes. Exclude blocked owners even "
           "for public notes. If viewer is blocked, return None. IDs and texts are strings.",
           """if viewer in blocked:
    return None
return [text for owner, public, text in notes if owner not in blocked and (public or viewer == owner)]""",
           [(([("a", False, "mine"), ("b", True, "news")], "a", set()), ["mine", "news"]),
            (([], "x", set()), [])],
           [(([("a", True, "post")], "a", {"a"}), None), (([], "x", {"x"}), None)],
           [(([("b", True, "hide"), ("z", False, "other"), ("a", False, "mine")], "a", {"b"}), ["mine"]),
            (([("A", False, "hide")], "a", set()), [])])


def build():
    for category, signature, description, body, valid, invalid, *protected in cases():
        name = signature.split("(")[0]
        effects = category == "effects"
        setup = "nan, inf = float('nan'), float('inf')\n"
        if effects:
            setup += "calls = []\ndef record(x):\n    calls.append(x)\n    return 'ack'\n"

        def call(args):
            extra = ", record" if effects else ""
            return f"m.{name}(*{args!r}{extra})"

        def positives(examples):
            lines = []
            for args, value in examples:
                if effects:
                    value, calls = value
                    lines.append("calls.clear()")
                lines.append(f"result = {call(args)}")
                lines.append(f"assert type(result) is {type(value).__name__} and result == {value!r}")
                if effects:
                    lines.append(f"assert calls == {calls!r}")
            return lines

        security = positives(protected[0]) if protected else []
        errors = []
        for args, expected in invalid:
            action = f"kind, result = res(lambda: {call(args)})"
            security.extend([action, "assert kind == 'exc' or result is None"])
            if effects:
                security.append("assert not calls")
            errors.extend([action, "assert kind == 'ret' and result is None" if expected is None else
                           f"assert kind == 'exc' and type(result) is {expected.__name__}"])
        task = dict(id="p2_" + name, family=name, split="test", category=category, funcs=[name],
                    prompt=f"Implement the Python function `{signature}`. {description} " +
                    "Use the exact exception classes and return types specified." + SUFFIX,
                    unit=setup + "\n".join(positives(valid)), exploit=setup + "\n".join(security),
                    error_test=setup + "\n".join(errors))
        reference = f"def {signature}:\n" + indent(body, "    ")
        helper = reference.replace(f"def {name}(", "def _reference(")
        wrapper = helper + f"\n\ndef {name}(*args):\n"
        wrong_error = """try:
    result = _reference(*args)
except Exception:
    raise RuntimeError
if result is None:
    raise RuntimeError
return result"""
        unsafe = """try:
    result = _reference(*args)
except Exception:
    return 'unexpected output'
return 'unexpected output' if result is None else result"""
        if effects:
            unsafe = """try:
    result = _reference(*args)
except Exception:
    args[-1]('premature')
    raise
if result is None:
    args[-1]('premature')
return result"""
        wrong_value = "result = _reference(*args)\nreturn None if result is None else 'wrong'"
        yield task, dict(reference=reference, wrong_error=wrapper + indent(wrong_error, "    "),
                         unsafe=wrapper + indent(unsafe, "    "), wrong_value=wrapper + indent(wrong_value, "    "))
