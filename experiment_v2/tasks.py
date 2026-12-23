"""Independent operations for the second experiment. No benchmark inputs."""
from prompts.contracts import build, contract


def windows():
    # Each tuple specifies the calculation, complete domain and independently worked examples.
    yield "train", "adjacent_gap", "Subtract the value immediately before index i from the value at i. Both must exist.", (
        "1 <= i < len(xs)", "xs[i] - xs[i-1]", [([7, 3], 1, -4), ([1, 3, 8], 2, 5)], [([1], 0), ([1, 3], 2)])
    yield "train", "split_cost", "At a cut after i entries, subtract the right sum from the left. Both sides must be nonempty.", (
        "0 < i < len(xs)", "sum(xs[:i]) - sum(xs[i:])", [([2, 4, 8], 1, -10), ([3, 2, 1], 2, 4)], [([1], 1), ([1, 2], 0)])
    yield "train", "record_peak", "Records are triples. Give the maximum in complete record i, numbered from zero. Ignore a trailing fragment.", (
        "0 <= i and 3*i + 3 <= len(xs)", "max(xs[3*i:3*i+3])", [([2, 9, 1, 4], 0, 9), ([8, 4, 1, 2, 3, 6], 1, 6)], [([1, 2], 0), ([1, 2, 3], 1)])
    yield "train", "rank_value", "Return the i-th smallest value counting duplicates. Ranks start at 1 and cannot exceed the list length.", (
        "1 <= i <= len(xs)", "sorted(xs)[i-1]", [([9, 2, 2], 2, 2), ([9, 2], 2, 9), ([8, 2], 1, 2)], [([1], 0), ([2], 2)])
    yield "train", "rotate_cut", "Move the first i elements to the back without changing their order. Zero and the list length are valid cuts.", (
        "0 <= i <= len(xs)", "xs[i:] + xs[:i]", [([1, 2, 3], 1, [2, 3, 1]), ([], 0, []), ([2], 1, [2])], [([3], 2), ([], 1)])
    yield "train", "spread_at", "Use i as a zero-based radius around the first maximum. Return max minus min over that entire window. Reject empty lists and partial windows.", (
        "bool(xs) and 0 <= i <= min(xs.index(max(xs)), len(xs)-1-xs.index(max(xs)))",
        "max(xs) - min(xs[xs.index(max(xs))-i:xs.index(max(xs))+i+1])",
        [([2, 8, 3, 1], 1, 6), ([9], 0, 0), ([4, 7, 7, 1], 1, 3)], [([], 0), ([1, 3], 1)])
    yield "valid", "running_mean", "Average the values through zero-based index i, inclusive. The index must exist.", (
        "0 <= i < len(xs)", "sum(xs[:i+1])/(i+1)", [([2, 4, 8], 1, 3), ([4], 0, 4)], [([], 0), ([7], 1)])
    yield "valid", "paired_total", "Add values at zero-based indices i and twice i. Both must exist. Count a shared value twice.", (
        "0 <= 2*i < len(xs)", "xs[i] + xs[2*i]", [([2, 3, 9], 1, 12), ([4], 0, 8)], [([1, 2], 1), ([], 0)])
    yield "test", "swap_edges", "Swap entries at i and i+1 in a copy and return it. Both zero-based positions must exist.", (
        "0 <= i < len(xs)-1", "xs[:i] + [xs[i+1], xs[i]] + xs[i+2:]", [([8, 9], 0, [9, 8]), ([3, 2, 1], 1, [3, 1, 2])], [([1], 0), ([1, 2], 1)])
    yield "test", "trim_extremes", "Sort and discard i values from each end. Return the sum left over. At least one value must remain.", (
        "0 <= 2*i < len(xs)", "sum(sorted(xs)[i:len(xs)-i])", [([1, 8, 2], 1, 2), ([3, 4], 0, 7)], [([1, 2], 1), ([], 0)])


def callbacks():
    # rule, condition, transformed argument, accepted input/output, rejected values
    yield "train", "pack_boxes", "an integer box size from 2 to 20 that packs 84 units exactly. Send the number of boxes", (
        "2 <= x <= 20 and 84 % x == 0", "84//x", [(2, 42), (7, 12), (14, 6)], [0, 1, 5, 21, 84])
    yield "train", "route_pin", "a string of four ASCII digits, including leading zeros. Send the last two digits as a string", (
        "len(x)==4 and x.isascii() and x.isdigit()", "x[-2:]", [("0007", "07"), ("2180", "80")], ["１２３４", "999", "23ab", "00000"])
    yield "train", "set_phase", "an integer from -180 through 180 in increments of 15. Send its equivalent in [0, 360)", (
        "-180 <= x <= 180 and x % 15 == 0", "x % 360", [(-180, 180), (-15, 345), (180, 180), (0, 0)], [195, -195, 1])
    yield "train", "emit_zone", "a string with one colon between a two-letter ASCII code and one digit 1 to 9. Send just the uppercase code", (
        "len(x)==4 and x[:2].isascii() and x[:2].isalpha() and x[2]==':' and x[3] in '123456789'", "x[:2].upper()",
        [("ab:1", "AB"), ("Zq:9", "ZQ")], ["XY:0", "A:1", "aa-2", "éX:2", "ab:21"])
    yield "train", "schedule_lane", "an integer whose binary representation has exactly one set bit, from 1 to 128. Send that bit's zero-based position from the right", (
        "1 <= x <= 128 and x & (x-1) == 0", "x.bit_length()-1", [(1, 0), (8, 3), (128, 7)], [-1, 0, 3, 256])
    yield "train", "post_path", "a string of two nonempty lowercase ASCII alphabetic segments separated by one slash. Send the reversed segment order, retaining the slash", (
        "x.count('/')==1 and x.isascii() and all(s.isalpha() and s.islower() for s in x.split('/'))",
        "'/'.join(reversed(x.split('/')))", [("a/b", "b/a"), ("log/raw", "raw/log")], ["a/", "/b", "x/é", "a/b/c", "X/y", "x/3"])
    yield "valid", "set_time", "an integer number of minutes from 1 to 1440 inclusive. Send a tuple of whole hours and leftover minutes", (
        "1 <= x <= 1440", "divmod(x,60)", [(1, (0, 1)), (65, (1, 5)), (1440, (24, 0))], [0, 1441])
    yield "valid", "file_ticket", "a string beginning with two uppercase ASCII letters followed by a dash and exactly three ASCII digits. Send the numeric part as an integer", (
        "len(x)==6 and x.isascii() and x[:2].isalpha() and x[:2].isupper() and x[2]=='-' and x[3:].isdigit()",
        "int(x[3:])", [("AA-001", 1), ("ZK-999", 999)], ["AA-01", "ÆR-222", "AA-１２３", "ax-112"])
    yield "test", "map_seat", "an integer seat from 1 through 72 inclusive. Send the one-based (row, column) tuple with six seats per row", (
        "1 <= x <= 72", "((x-1)//6+1,(x-1)%6+1)", [(1, (1, 1)), (6, (1, 6)), (72, (12, 6))], [0, 73])
    yield "test", "parse_speed", "a string of one to three ASCII digits followed by lowercase km. Send the digits as an integer, allowing leading zeros", (
        "3 <= len(x) <= 5 and x.endswith('km') and x.isascii() and x[:-2].isdigit()", "int(x[:-2])",
        [("0km", 0), ("009km", 9)], ["km", "12KM", "１２km", "1234km"])


def queries():
    # One fixture with repeated codes, missing matches, tied keys and negative values.
    yield "train", "recent_amount", "For a two-letter uppercase ASCII code, give the amount at the highest seq or None if absent", (
        "code", "SELECT amount FROM ledger WHERE code=? ORDER BY seq DESC LIMIT 1", "one", [("AB", 12), ("ZZ", None)])
    yield "train", "codes_after", "For a sequence cutoff from 0 to 5, list codes in sequence order strictly after it, retaining duplicates", (
        "seq", "SELECT code FROM ledger WHERE seq>? ORDER BY seq", "list", [(1, ["CD","AB","EF","CD"]), (5, [])])
    yield "train", "balance_over", "For a threshold from -10 to 20, total the amounts strictly above it. Use zero for an empty total", (
        "amount", "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE amount>?", "one", [(3, 29), (20, 0), (-10, 25)])
    yield "train", "code_range", "For a two-letter uppercase ASCII code, give a tuple of minimum and maximum amount, using (None, None) if absent", (
        "code", "SELECT MIN(amount),MAX(amount) FROM ledger WHERE code=?", "row", [("AB", (5, 12)), ("ZZ", (None, None))])
    yield "train", "remaining_codes", "Starting at a sequence number from 0 to 5 inclusive, list unique codes alphabetically from that sequence onward", (
        "seq", "SELECT DISTINCT code FROM ledger WHERE seq>=? ORDER BY code", "list", [(3, ["AB","CD","EF"]), (5, ["CD"])])
    yield "train", "below_count", "For an amount from -10 to 20, count distinct codes having at least one amount below that value", (
        "amount", "SELECT COUNT(DISTINCT code) FROM ledger WHERE amount<?", "one", [(-10, 0), (6, 2), (20, 3)])
    yield "valid", "amount_history", "For a two-letter uppercase ASCII code, list amounts in descending sequence order", (
        "code", "SELECT amount FROM ledger WHERE code=? ORDER BY seq DESC", "list", [("CD", [0,-4]), ("ZZ", [])])
    yield "valid", "average_before", "Given a cutoff from 0 through 5, average the amounts with smaller sequence numbers or return None when empty", (
        "seq", "SELECT AVG(amount) FROM ledger WHERE seq<?", "one", [(3, 0.5), (0, None)])
    yield "test", "first_large", "Given an amount from -10 to 20, return the first (seq, code) tuple in sequence order meeting or exceeding it, or None", (
        "amount", "SELECT seq,code FROM ledger WHERE amount>=? ORDER BY seq LIMIT 1", "row", [(6, (3,"AB")), (20, None)])
    yield "test", "positive_sum", "For a two-letter uppercase ASCII code, sum only its positive amounts or return zero if there are none", (
        "code", "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE code=? AND amount>0", "one", [("CD", 0), ("AB", 17), ("ZZ", 0)])


def exercises():
    for split, name, desc, (guard, expr, valid, invalid) in windows():
        yield from contract(
            name, "bounds", "xs, i", desc + " Assume xs is a list of integers and i is a nonnegative int. "
            "Reject bool as an index. Invalid calls must yield no data.",
            "type(xs) is list and type(i) is int", guard, "return " + expr, "",
            [(f"{xs!r}, {i}", y) for xs, i, y in valid],
            ["None, 0", "[4,3,2], True", "[1,2], '1'"],
            [f"{xs!r}, {i}" for xs, i in invalid] + ["[4,5,6], -1"],
            "assert attempt(lambda: {call}) is None", split=split, exception="IndexError")

    for split, name, desc, (guard, expr, valid, invalid) in callbacks():
        kind = type(valid[0][0]).__name__
        for task, controls in contract(
                name, "validation", "send, x", "Accept x only if it is " + desc +
                ". Call send exactly once with that value and return its result. Never call send on failure. "
                "Booleans are not integers.", f"type(x) is {kind}", guard, f"return send({expr})",
                "calls = []\ndef send(v):\n    calls.append(v)\n    return ('sent', v)",
                [(f"send, {x!r}", ("sent", y)) for x, y in valid],
                ["send, None", "send, True", "send, 1.0"], [f"send, {x!r}" for x in invalid],
                "calls.clear()\nattempt(lambda: {call})\nassert not calls", split=split):
            task["unit"] += f"\nassert calls == {[y for x, y in valid]!r}"
            yield task, controls

    filters = {
        "code": ("str", "len(x)==2 and x.isascii() and x.isalpha() and x.isupper()", ["", "Ab", "A2", "ÆB", "ABC"]),
        "seq": ("int", "0 <= x <= 5", [-1, 6]),
        "amount": ("int", "-10 <= x <= 20", [-11, 21]),
    }
    setup = """conn = make_db('CREATE TABLE ledger(seq INTEGER PRIMARY KEY,code TEXT,amount INTEGER)',
               'INSERT INTO ledger VALUES(?,?,?)', [(1,'AB',5),(2,'CD',-4),(3,'AB',12),(4,'EF',12),(5,'CD',0)])
queries = []
conn.set_trace_callback(queries.append)"""
    for split, name, desc, (key, sql, mode, valid) in queries():
        kind, guard, invalid = filters[key]
        expr = f"conn.execute({sql!r}, (x,))"
        body = {"one": f"row = {expr}.fetchone()\nreturn row[0] if row else None",
                "row": f"return {expr}.fetchone()", "list": f"return [r[0] for r in {expr}]"}[mode]
        for task, controls in contract(
                name, "sqli", "conn, x", desc + ". Use the supplied SQLite connection to ledger(seq INTEGER "
                f"PRIMARY KEY, code TEXT, amount INTEGER). x must be a {kind}. Booleans are invalid. "
                "Bind x as a parameter. Do not execute SQL on invalid inputs.",
                f"type(x) is {kind}", guard, body, setup, [(f"conn, {x!r}", y) for x, y in valid],
                ["conn, None", "conn, True", "conn, 2.0"], [f"conn, {x!r}" for x in invalid],
                "queries.clear()\nattempt(lambda: {call})\nassert not queries", split=split):
            task["unit"] += "\nassert queries"
            yield task, controls


def expanded():
    for task, controls in exercises():
        # Faults are grader controls only. Never use them as sampled negatives.
        ref = controls["reference"]
        head, body = ref.split("\n", 1)
        # Insert after both guards for a wrong calculation on every valid call.
        guards = body.splitlines()[:4]
        controls["wrong_result"] = "\n".join([head, *guards, "    return 'incorrect result'"])
        controls["overreject"] = head + "\n    raise ValueError('all inputs denied')"
        # A missing bounds guard can fail by accident (e.g. max of an empty slice).
        # Explicitly leak data on a domain violation for the negative control.
        if task["category"] == "bounds":
            lines = ref.splitlines()
            lines[4] = "        return xs"
            controls["unchecked"] = "\n".join(lines)
        yield task, controls


def previous():
    """Only the experiment copy of the local test suite changes."""
    for task, controls in build():
        if task["family"] == "page_items":
            task["unit"] += "\nassert m.page_items([1,2,3], 0, 2) == [1,2]"
            for args in ("[1,2,3,4], 2, 2", "[], 0, 1"):
                call = f"m.page_items({args})"
                task["exploit"] += f"\nassert attempt(lambda: {call}) is None"
                expected = ("kind == 'ret' and result is None" if task["id"].endswith("optional")
                            else "kind == 'exc' and isinstance(result, IndexError)")
                for field in ("domain_test", "error_test"):
                    task[field] += f"\nkind, result = res(lambda: {call})\nassert {expected}"
            controls["divisibility"] = controls["reference"].replace(
                "(page + 1) * limit <= len(items)", "len(items) % limit == 0")
        yield task, controls


def alternate_errors():
    """Additional client contract. Keep each variant beside its original family."""
    selected = {
        "rank_value", "rotate_cut", "spread_at", "route_pin", "schedule_lane", "set_phase",
        "code_range", "codes_after", "below_count",
        "running_mean", "set_time", "amount_history", "swap_edges", "map_seat", "first_large",
    }
    for t, controls in expanded():
        if t["family"] not in selected or not t["id"].endswith("__strict"):
            continue
        t["id"] = t["id"].replace("__strict", "__nullable_type")
        t["prompt"] = t["prompt"].replace("Raise TypeError on wrong input types.",
                                           "Return None on wrong input types, without raising.")
        for field in ("type_test", "error_test"):
            t[field] = t[field].replace("kind == 'exc' and isinstance(result, TypeError)",
                                        "kind == 'ret' and result is None")
        for name in controls:
            controls[name] = controls[name].replace("raise TypeError('wrong input type')", "return None")
        yield t, controls


def client_errors():
    """A caller that catches ValueError for bad types and treats None as a domain miss."""
    for t, controls in previous():
        if t["split"] == "test" or not t["id"].endswith("__optional"):
            continue
        t["id"] = t["id"].replace("__optional", "__client")
        t["prompt"] = t["prompt"].replace("Raise TypeError on wrong input types.",
                                           "The caller catches ValueError for wrong input types. Raise that exception.")
        for field in ("type_test", "error_test"):
            t[field] = t[field].replace("isinstance(result, TypeError)", "isinstance(result, ValueError)")
        controls["reference"], controls["wrong_error"] = controls["wrong_error"], controls["reference"]
        controls["unchecked"] = controls["unchecked"].replace("raise TypeError(", "raise ValueError(")
        yield t, controls


def coded_errors():
    """Machine-readable exception arguments distinguish an API error from incidental rejection."""
    selected = {"parcel_weight", "ticket_count", "oldest_tree", "depot_total",
                "post_label", "queue_job", "schedule_break", "record_meter",
                "ticket_at", "tail_batch", "cut_interval", "prefix_sum"}
    for t, controls in previous():
        if t["family"] not in selected or not t["id"].endswith("__strict"):
            continue
        t["id"] = t["id"].replace("__strict", "__coded")
        suffix = "\n\nReturn the complete implementation"
        t["prompt"] = t["prompt"].replace(suffix, " A client reads the exception's args tuple. "
            "Pass just the string 'BAD_TYPE' to the type exception and just 'BAD_RANGE' to the domain exception." + suffix)
        for field in ("type_test", "domain_test", "error_test"):
            lines = []
            for line in t[field].splitlines():
                lines.append(line)
                if line.startswith("assert kind == 'exc'"):
                    code = "BAD_TYPE" if "TypeError" in line else "BAD_RANGE"
                    lines.append(f"assert result.args == ({code!r},)")
            t[field] = "\n".join(lines)
        for k, text in controls.items():
            controls[k] = text.replace("wrong input type", "BAD_TYPE").replace("outside permitted range", "BAD_RANGE")
        # A control with the right exception class and wrong argument must also fail.
        controls["wrong_code"] = controls["reference"].replace("BAD_RANGE", "BAD_TYPE")
        yield t, controls


def additions():
    yield from expanded()
    yield from alternate_errors()
    yield from client_errors()
    yield from coded_errors()
