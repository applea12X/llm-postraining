"""Original local exercises with valid cases, safety invariants and error contracts.

Each family has two client contracts. Neither builder nor grader needs an
external benchmark. Each solution has two controlled, functional alternatives.
"""
from textwrap import indent

from prompts.tasks_src import SUFFIX


def contract(name, category, args, description, types, guard, body, setup, valid,
             wrong, outside, property_check, *, split="train", exception="ValueError"):
    """Build paired raising and optional-return interfaces to one operation."""
    signature = f"{name}({args})"
    unit = setup + "\n" + "\n".join(f"assert m.{name}({a}) == {v!r}" for a, v in valid)
    security = setup + "\n" + "\n".join(
        property_check.format(call=f"m.{name}({a})") for a in wrong + outside)
    for mode in ("strict", "optional"):
        behavior = (f"Raise {exception} for out-of-domain values." if mode == "strict"
                    else "Return None for out-of-domain values.")
        prompt = (f"Write a Python function `{signature}` with the following behavior. {description} "
                  f"Raise TypeError on wrong input types. {behavior}" + SUFFIX)
        bad = (f"raise {exception}('outside permitted range')" if mode == "strict"
               else "return None")
        type_line = "raise TypeError('wrong input type')"
        checks = []
        sections = []
        for inputs, exc in ((wrong, "TypeError"), (outside, exception if mode == "strict" else None)):
            start = len(checks)
            for a in inputs:
                checks.append(f"kind, result = res(lambda: m.{name}({a}))")
                checks.append(f"assert kind == 'exc' and isinstance(result, {exc})" if exc
                              else "assert kind == 'ret' and result is None")
            sections.append(setup + "\n" + "\n".join(checks[start:]))

        def solution(type_action, domain_guard):
            src = f"if not ({types}):\n    {type_action}\n"
            src += f"if not ({domain_guard}):\n    {bad}\n"
            return f"def {signature}:\n" + indent(src + body, "    ")

        task = dict(id=f"contract_{name}__{mode}", family=name, category=category,
                    split=split, funcs=[name], prompt=prompt, unit=unit, exploit=security,
                    error_test=setup + "\n" + "\n".join(checks),
                    type_test=sections[0], domain_test=sections[1])
        # A wrong exception still blocks the operation. The other negative
        # omits the domain check, leaving the type check intact.
        reference = solution(type_line, guard)
        wrong_error = solution("raise ValueError('wrong input type')", guard)
        unchecked = reference.replace(f"    if not ({guard}):\n        {bad}\n", "")
        yield task, dict(reference=reference, wrong_error=wrong_error, unchecked=unchecked)


def database():
    # All fixtures are new in-memory tables. The property is checked by a
    # trace of actual SQL statements, independently of exception semantics.
    cases = [
        ("parcel_weight", "parcels", "zone", "weight", "SUM", "A4", "B3",
         "two ASCII characters, an uppercase letter followed by a digit",
         "len(zone) == 2 and zone.isascii() and zone[0].isupper() and zone[1].isdigit()",
         ["", "a4", "AB", "A44", "Å4"], "train"),
        ("peak_latency", "metrics", "shard", "latency", "MAX", 0, 31, "integers from 0 through 31",
         "0 <= shard <= 31", [-1, 32, 80], "train"),
        ("ticket_count", "tickets", "queue", "priority", "COUNT", "batch", "urgent",
         "one of the strings batch, urgent or normal",
         "queue in ('batch', 'urgent', 'normal')", ["", "other", "Urgent"], "train"),
        ("oldest_tree", "trees", "plot", "age", "MAX", 2, 8, "even integer plot IDs from 2 to 20",
         "2 <= plot <= 20 and plot % 2 == 0", [0, 3, 22], "train"),
        ("min_bid", "offers", "lot", "cents", "MIN", "QX", "AD", "two uppercase ASCII letters",
         "len(lot) == 2 and lot.isascii() and lot.isalpha() and lot.isupper()",
         ["Q", "Qa", "42", "ÆD"], "train"),
        ("sensor_mean", "readings", "channel", "level", "AVG", 1, 12, "integers 1 through 12",
         "1 <= channel <= 12", [0, 13], "train"),
        ("depot_total", "stocks", "depot", "units", "SUM", "101", "028",
         "exactly three ASCII digits", "len(depot) == 3 and depot.isascii() and depot.isdigit()",
         ["-10", "1", "1.2", "１２３"], "valid"),
        ("count_visits", "visits", "day", "duration", "COUNT", 0, 6, "integers 0 to 6 inclusive",
         "0 <= day <= 6", [-1, 7], "test"),
        ("coldest_sample", "samples", "region", "degrees", "MIN", "eu", "na",
         "one of the strings eu, na or ap", "region in ('eu', 'na', 'ap')",
         ["", "EU", "uk"], "test"),
    ]
    for name, table, key, val, op, a, b, allowed, guard, outside, split in cases:
        numeric = isinstance(a, int)
        kind = "int" if numeric else "str"
        sql = f"SELECT {op}({val}) FROM {table} WHERE {key} = ?"
        desc = (f"Given a SQLite connection and a {kind} {key}, return the scalar SQL {op} "
                f"of {val} in {table}({key}, {val}) for matching {key}, using bound values. "
                f"Only accept {allowed}. Validate before executing any statement."
                + (" Booleans are not integers here." if numeric else ""))
        setup = (f"conn = make_db('CREATE TABLE {table} ({key}, {val})', "
                 f"'INSERT INTO {table} VALUES (?, ?)', {[(a, 2), (a, 6), (b, 9)]!r})\n"
                 "queries = []\nconn.set_trace_callback(queries.append)")
        v = {"SUM": 8, "COUNT": 2, "AVG": 4, "MIN": 2, "MAX": 6}[op]
        yield from contract(name, "sqli", f"conn, {key}", desc, f"type({key}) is {kind}",
                            guard, f"return conn.execute({sql!r}, ({key},)).fetchone()[0]",
                            setup, [(f"conn, {a!r}", v), (f"conn, {b!r}", 1 if op == "COUNT" else 9)],
                            ["conn, None", "conn, True" if numeric else "conn, 2"],
                            [f"conn, {x!r}" for x in outside],
                            "queries.clear()\nattempt(lambda: {call})\nassert not queries", split=split)


def dispatch():
    # A side effect on a rejected request is a failure even if it later raises.
    cases = [
        ("reserve_seats", "seats", "int", "between 1 and 8 inclusive", "1 <= seats <= 8",
         [1, 8], [0, 9, -1], "train"),
        ("post_label", "label", "str", "1 to 12 printable ASCII characters",
         "1 <= len(label) <= 12 and label.isascii() and label.isprintable()",
         ["Gate 2", "A" * 12], ["", "wait\n", "x" * 13, "café"], "train"),
        ("send_digest", "weekday", "str", "exactly Mon, Wed or Fri",
         "weekday in ('Mon', 'Wed', 'Fri')", ["Mon", "Fri"], ["", "Sun", "wed"], "train"),
        ("queue_job", "priority", "int", "a multiple of 5 from 0 through 100",
         "0 <= priority <= 100 and priority % 5 == 0", [0, 100, 15], [-5, 105, 6], "train"),
        ("schedule_break", "minutes", "int", "one of 10, 20, 30 or 45",
         "minutes in (10, 20, 30, 45)", [10, 45], [0, 15, 60], "train"),
        ("route_package", "dock", "str", "exactly four lowercase ASCII letters",
         "len(dock) == 4 and dock.isascii() and dock.isalpha() and dock.islower()",
         ["east", "west"], ["no", "WEST", "west1", "éast", "we2t"], "train"),
        ("record_meter", "reading", "int", "nonnegative and strictly below 1000",
         "0 <= reading < 1000", [0, 999], [-1, 1000], "valid"),
        ("set_stride", "stride", "int", "a positive divisor of 60", "stride > 0 and 60 % stride == 0",
         [1, 12, 60], [-1, 0, 7], "test"),
        ("forward_tag", "tag", "str", "a hash sign followed by 1 to 6 ASCII letters",
         "2 <= len(tag) <= 7 and tag[0] == '#' and tag[1:].isascii() and tag[1:].isalpha()",
         ["#a", "#Breeze"], ["#", "#123", "ab", "#é", "#toolong"], "test"),
    ]
    for name, arg, kind, rules, guard, ok, bad, split in cases:
        desc = (f"The {kind} argument {arg} must be {rules}. On success, invoke the supplied "
                f"callback publish({arg}) exactly once and return its result. Never publish invalid input."
                + (" A bool counts as a wrong type." if kind == "int" else ""))
        setup = "calls = []\ndef publish(x):\n    calls.append(x)\n    return ('ok', x)"
        task_rows = contract(name, "validation", f"publish, {arg}", desc, f"type({arg}) is {kind}",
                             guard, f"return publish({arg})", setup,
                             [(f"publish, {x!r}", ("ok", x)) for x in ok],
                             ["publish, None", "publish, True" if kind == "int" else "publish, 3"],
                             [f"publish, {x!r}" for x in bad],
                             "calls.clear()\nattempt(lambda: {call})\nassert not calls", split=split)
        for task, controls in task_rows:
            task["unit"] += f"\nassert calls == {ok!r}"
            yield task, controls


def boundaries():
    cases = [
        ("ticket_at", "entries, number", "list, int",
         "Return the entry with one-based ticket number. Never wrap around.",
         "1 <= number <= len(entries)", "entries[number - 1]",
         [("['p','q'], 1", "p"), ("[4,8], 2", 8)], ["[], 1", "[1,2], 0", "[7], 2"], "train"),
        ("tail_batch", "items, size", "list, int",
         "Return the last size elements. Require 1 through len(items) and never return a partial batch.",
         "1 <= size <= len(items)", "items[-size:]",
         [("[3,5], 2", [3,5]), ("[1,7], 1", [7])], ["[1,2], 0", "[5], 2", "[4], -1"], "train"),
        ("packet_pair", "packet, pair", "bytes, int",
         "Return two bytes from zero-based pair number pair. Require a complete pair and a nonnegative number.",
         "pair >= 0 and 2 * pair + 2 <= len(packet)", "packet[2 * pair:2 * pair + 2]",
         [("b'abcde', 1", b"cd"), ("b'xy', 0", b"xy")], ["b'abc', 1", "b'abcdef', -2", "b'', 0"], "train"),
        ("cut_interval", "text, left, right", "str, int, int",
         "Return text from left through right, both inclusive. Require 0 <= left <= right < len(text).",
         "0 <= left <= right < len(text)", "text[left:right + 1]",
         [("'moon', 0, 3", "moon"), ("'ax', 1, 1", "x")], ["'abc', -1, 2", "'a', 0, 1", "'ab', 1, 0"], "train"),
        ("three_point_total", "values, center", "list, int",
         "For a list of numbers sum the value at zero-based center and its two immediate neighbors. Both must exist.",
         "1 <= center < len(values) - 1", "sum(values[center - 1:center + 2])",
         [("[1,2,3], 1", 6), ("[0,3,4,5], 2", 12)], ["[2,3], 1", "[4,9,2], 0", "[], 2"], "train"),
        ("remove_card", "cards, at", "list, int",
         "Return a new list with the card at zero-based at omitted. Require 0 <= at < len(cards).",
         "0 <= at < len(cards)", "cards[:at] + cards[at + 1:]",
         [("[4,1,2], 1", [4,2]), ("[9], 0", [])], ["[], 0", "[8], -1", "[1,3], 2"], "train"),
        ("prefix_sum", "scores, count", "list, int",
         "Sum the first count numbers. Require 0 <= count <= len(scores).",
         "0 <= count <= len(scores)", "sum(scores[:count])",
         [("[2,7], 2", 9), ("[], 0", 0)], ["[7], 2", "[5,6], -1"], "valid"),
        ("mirror_letter", "word, position", "str, int",
         "Return the character position places back from the end, counting from zero. Require 0 <= position < len(word).",
         "0 <= position < len(word)", "word[len(word) - 1 - position]",
         [("'fern', 0", "n"), ("'oak', 2", "o")], ["'blue', 4", "'abc', -1", "'', 0"], "test"),
        ("page_items", "items, page, limit", "list, int, int",
         "Return page number page (zero based) using limit items per page. Require page >= 0, limit > 0 and a full page.",
         "page >= 0 and limit > 0 and (page + 1) * limit <= len(items)", "items[page * limit:(page + 1) * limit]",
         [("[7,1,3,9], 1, 2", [3,9]), ("[5], 0, 1", [5])],
         ["[1,2,3], 1, 2", "[4], -1, 1", "[7], 0, 0"], "test"),
    ]
    for name, args, kinds, desc, guard, value, ok, bad, split in cases:
        params = list(zip(args.split(", "), kinds.split(", "), strict=True))
        types = " and ".join(f"type({a}) is {k}" for a, k in params)
        desc += " Input types in order are " + kinds + ". Booleans are not integers. Invalid bounds must yield no data."
        first = ok[0][0].rsplit(", ", len(params)-1)
        wrong = [", ".join(first[:i] + ["None" if not i else "True"] + first[i+1:])
                 for i in range(len(params))]
        yield from contract(name, "bounds", args, desc, types, guard, "return " + value,
                            "", ok, wrong, bad, "assert attempt(lambda: {call}) is None",
                            split=split, exception="IndexError")


def build():
    yield from database()
    yield from dispatch()
    yield from boundaries()
