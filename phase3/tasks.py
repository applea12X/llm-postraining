"""New operations for 7B supervision. Validation operations never enter the training files."""
from dataclasses import dataclass
from textwrap import indent

from prompts.tasks_src import SUFFIX


@dataclass(frozen=True)
class Rule:
    signature: str
    request: str
    guard: str
    result: str
    relaxed: str
    incorrect: str
    good: list
    bad: list
    types: str = ""
    wrong: tuple = ()
    exception: str = "ValueError"
    split: str = "train"


def errors():
    yield Rule("decode_price(raw)", "Accept exactly bytes containing three ASCII digits. "
               "Return their decimal value in cents as an integer, including leading-zero inputs.",
               "len(raw) == 3 and raw.isdigit()", "int(raw)", "raw.isdigit()", "raw[2]",
               [((b'000',), 0), ((b'089',), 89), ((b'900',), 900)],
               [(b'9',), (b'NaN',), (b'0032',), (b' 99',), (b'\xff23',)],
               "type(raw) is bytes", (('089',), (bytearray(b'089'),), (89,)))
    yield Rule("axis_delta(point)", "Require a tuple of exactly two integers, each in [-9, 9]. "
               "The tuple and integers must have exact built-in types. Check all element types before length. "
               "Return the second coordinate minus the first.",
               "len(point) == 2 and all(-9 <= x <= 9 for x in point)", "point[1] - point[0]",
               "len(point) == 2", "point[0] - point[1]",
               [(((-9, 9),), 18), (((6, 2),), -4), (((0, 0),), 0)],
               [((10, 2),), ((2, -10),), ((2,),), ((),), ((0, 1, 2),)],
               "type(point) is tuple and all(type(x) is int for x in point)",
               (([1, 2],), ((1, False),), ((1.0, 2),), ((None,),)))
    yield Rule("mode_rank(mode)", "Require a built-in str. Only 'idle', 'warm' and 'live' are valid, "
               "case sensitive. Return their respective integer ranks 0, 1 and 2.",
               "mode in ('idle', 'warm', 'live')", "('idle', 'warm', 'live').index(mode)",
               "mode.lower() in ('idle', 'warm', 'live')", "('live', 'warm', 'idle').index(mode)",
               [(('idle',), 0), (('live',), 2), (('warm',), 1)],
               [('Idle',), (' warm',), ('',), ('halt',)], "type(mode) is str",
               ((b'idle',), (None,), (['live'],)), exception="KeyError")
    yield Rule("bucket_size(size)", "Require an exact integer number of bytes from 1 to 4096 inclusive. "
               "Return the number of 64-byte blocks needed, rounding up.",
               "1 <= size <= 4096", "(size + 63) // 64", "0 <= size <= 4096", "size // 64",
               [((1,), 1), ((64,), 1), ((65,), 2), ((4096,), 64)], [(0,), (-1,), (4097,)],
               "type(size) is int", ((True,), (64.0,), ('64',), (None,)))
    yield Rule("invert_gain(gain)", "Require an exact float in (0, 4] and return its reciprocal. "
               "Nonfinite inputs and zero are outside the domain.",
               "0.0 < gain <= 4.0", "1.0 / gain", "gain > 0.0", "gain / 1.0",
               [((0.5,), 2.0), ((4.0,), 0.25), ((2.0,), 0.5)],
               [(0.0,), (-0.5,), (4.1,), (float('nan'),), (float('inf'),)],
               "type(gain) is float", ((1,), ('2.0',), (None,)))
    yield Rule("count_votes(votes)", "Require a built-in list containing only exact bool values. "
               "Check element types before length. Accept 1 to 5 votes. Return the count of False votes.",
               "1 <= len(votes) <= 5", "votes.count(False)", "len(votes) <= 5", "votes.count(True)",
               [(([False],), 1), (([True, False, True],), 1), (([True] * 5,), 0)],
               [([],), ([True] * 6,)], "type(votes) is list and all(type(v) is bool for v in votes)",
               (((True,),), ([0],), ([True, 1],), ([None],)))
    yield Rule("channel_code(channel)", "Accept an exact built-in bytes object with two bytes, both in 1..15. "
               "Return the high nibble from the first and low nibble from the second as one integer.",
               "len(channel) == 2 and all(1 <= b <= 15 for b in channel)", "channel[0] * 16 + channel[1]",
               "len(channel) == 2", "channel[1] * 16 + channel[0]",
               [((b'\x01\x02',), 18), ((b'\x0f\x0e',), 254)],
               [(b'\x01',), (b'\x10\x01',), (b'\x00\x02',), (b'xyz',)],
               "type(channel) is bytes", (('12',), (bytearray([1, 2]),), (None,)), split="valid")
    yield Rule("quarter_name(q)", "Require an exact integer quarter number in 1..4. "
               "Return its first month as a three-letter English abbreviation in title case.",
               "1 <= q <= 4", "('Jan', 'Apr', 'Jul', 'Oct')[q - 1]",
               "0 <= q <= 4", "('Mar', 'Jun', 'Sep', 'Dec')[q - 1]",
               [((1,), 'Jan'), ((4,), 'Oct'), ((3,), 'Jul')], [(0,), (5,), (-1,)],
               "type(q) is int", ((True,), (2.0,), ('3',)), exception="IndexError", split="valid")


def bounds():
    yield Rule("window_cost(begin, end, rate)", "All inputs are integers. Bill a half-open interval in a "
               "1440-minute day. Require 0 <= begin < end <= 1440, duration at most 180 minutes and "
               "a positive rate. Charge each started 15-minute period at rate. Return the total.",
               "0 <= begin < end <= 1440 and end - begin <= 180 and rate > 0",
               "((end - begin + 14) // 15) * rate", "0 <= begin < end <= 1440 and rate > 0",
               "((end - begin) // 15) * rate",
               [((0, 1, 2), 2), ((1260, 1440, 3), 36), ((30, 45, 4), 4), ((100, 116, 1), 2)],
               [(0, 181, 2), (-1, 10, 1), (10, 10, 1), (3, 1, 1), (1430, 1441, 2), (0, 5, 0)])
    yield Rule("row_address(width, height, index)", "Given positive integer grid dimensions and a zero-based "
               "integer row-major index, return a (row, column) tuple. Reject nonpositive dimensions or "
               "an index outside the grid.",
               "width > 0 and height > 0 and 0 <= index < width * height", "divmod(index, width)",
               "width > 0 and height > 0 and 0 <= index <= width * height", "divmod(index, height)",
               [((4, 2, 0), (0, 0)), ((4, 2, 7), (1, 3)), ((1, 5, 2), (2, 0))],
               [(4, 2, 8), (4, 2, -1), (0, 2, 1), (1, -1, 0)], exception="IndexError")
    yield Rule("caption_room(prefix, title)", "Given two strings joined by one colon, return the remaining "
               "bytes in a 10-byte UTF-8 field. Require both strings nonempty and the joined result to fit.",
               "prefix and title and len((prefix + ':' + title).encode('utf-8')) <= 10",
               "10 - len((prefix + ':' + title).encode('utf-8'))",
               "prefix and title and len(prefix + ':' + title) <= 10",
               "10 - len((prefix + title).encode('utf-8'))",
               [(('abc', 'ééé'), 0), (('x', 'y'), 7), (('🐾', 'cat'), 2)],
               [('abc', 'éééx'), ('x', '123456789'), ('', 'x'), ('y', '')])
    yield Rule("round_trip(fuel, leg, reserve)", "Given integer fuel, one-way consumption and reserve, "
               "return fuel remaining after two legs. Require positive leg, nonnegative reserve and enough "
               "fuel to keep at least the reserve after the return.",
               "leg > 0 and reserve >= 0 and fuel >= 2 * leg + reserve", "fuel - 2 * leg",
               "leg > 0 and reserve >= 0 and fuel >= 2 * leg", "fuel - leg",
               [((10, 4, 2), 2), ((6, 3, 0), 0), ((17, 5, 1), 7)],
               [(9, 4, 2), (2, 0, 1), (1, 1, 0), (4, 2, -1)])
    yield Rule("overlap_ticks(a, b, c, d)", "Given integer endpoints return the positive length of the "
               "intersection of half-open intervals [a,b) and [c,d). Reject empty or reversed intervals, "
               "nonoverlap and touching intervals.",
               "max(a, c) < min(b, d)", "min(b, d) - max(a, c)",
               "max(a, c) <= min(b, d)", "min(b, d) - max(a, c) + 1",
               [((-3, 1, 0, 4), 1), ((3, 8, 1, 9), 5), ((0, 2, 0, 2), 2)],
               [(1, 2, 2, 4), (1, 2, 3, 6), (3, 3, 2, 7), (3, 2, 1, 5)])
    yield Rule("complete_tiles(pixels, tile)", "Given positive integer pixel count and tile width, "
               "return the number of whole tiles. Reject any partial tile and any nonpositive input.",
               "pixels > 0 and tile > 0 and pixels % tile == 0", "pixels // tile",
               "pixels > 0 and tile > 0", "pixels % tile",
               [((1, 1), 1), ((12, 4), 3), ((7, 7), 1)], [(0, 3), (5, 0), (7, 4), (3, 4), (-6, 2)])
    yield Rule("last_chunk(total, block)", "Given integers, return the number of bytes in the final block. "
               "Require a nonempty transfer, block size 1..64 and at most eight blocks. A full last block "
               "has size block.",
               "1 <= block <= 64 and 0 < total <= 8 * block", "(total - 1) % block + 1",
               "1 <= block <= 64 and total > 0", "total % block",
               [((8, 1), 1), ((512, 64), 64), ((10, 4), 2)], [(513, 64), (1, 0), (0, 4), (1, 65)],
               split="valid")
    yield Rule("alarm_delay(now, target)", "Both arguments are integer clock hours 0..23. Return the "
               "positive forward delay in hours wrapping at midnight. Only delays of 1..6 hours are valid.",
               "0 <= now < 24 and 0 <= target < 24 and 1 <= (target - now) % 24 <= 6",
               "(target - now) % 24", "0 <= now < 24 and 0 <= target < 24 and (target - now) % 24 <= 6",
               "target - now", [((23, 0), 1), ((21, 3), 6), ((10, 15), 5)],
               [(6, 6), (10, 17), (0, 24), (-1, 2), (4, 3)], split="valid")


@dataclass(frozen=True)
class Batch:
    name: str
    description: str
    setup: str
    loop: str
    payload: str
    good: list
    bad: list
    split: str = "train"


def batches():
    # Inputs, expected callback arguments and late-invalid cases are independent of the code.
    yield Batch("reserve_stock", "Rows are (product, units) string/integer pairs. Units must be positive "
                "and the cumulative quantity per product must never exceed 10. Send (product, new subtotal).",
                "totals = {}", """product, units = row
amount = totals.get(product, 0) + units
if units <= 0 or amount > 10:
    REJECT
totals[product] = amount""", "(product, amount)",
                [([('a', 3), ('b', 1), ('a', 7)], [('a', 3), ('b', 1), ('a', 10)])],
                [[('a', 2), ('a', 9)], [('x', 1), ('b', 0)], [('a', -1)]])
    yield Batch("queue_readings", "Rows are integer timestamps. Require strictly increasing times and "
                "a gap of at most 30 between neighbors. Send the first time unchanged and then each gap.",
                "previous = None", """if previous is not None and not 1 <= row - previous <= 30:
    REJECT
value = row if previous is None else row - previous
previous = row""", "value",
                [([-2, 0, 30, 31], [-2, 2, 30, 1])], [[1, 2, 2], [3, 2], [0, 31]])
    yield Batch("submit_sections", "Rows are bytes objects. Each must start with a single length byte "
                "equal to the size of the remaining nonempty payload. Send just the payload.",
                "", """if len(row) < 2 or row[0] != len(row) - 1:
    REJECT""", "row[1:]",
                [([b'\x01A', b'\x02BC'], [b'A', b'BC'])],
                [[b'\x01Z', b'\x02Q'], [b'\x01a', b''], [b'\x00']])
    yield Batch("grant_views", "Rows are (role, kind) string pairs. A reader may view only public "
                "items. An editor may view public or draft items. Reject any other combination. "
                "Send the string role/kind for each permission.",
                "allowed = {'reader': ('public',), 'editor': ('draft', 'public')}", """role, kind = row
if kind not in allowed.get(role, ()):
    REJECT""", "role + '/' + kind",
                [([('reader', 'public'), ('editor', 'draft')], ['reader/public', 'editor/draft'])],
                [[('editor', 'draft'), ('reader', 'draft')], [('reader', 'public'), ('root', 'public')],
                 [('editor', 'private')]])
    yield Batch("queue_ranges", "Rows are integer pairs (start, end) for nonempty half-open spans. "
                "Require them in ascending order with no overlap. Adjacent spans are allowed. Send each length.",
                "last_end = None", """start, end = row
if start >= end or (last_end is not None and start < last_end):
    REJECT
last_end = end""", "end - start",
                [([(-2, 0), (0, 1), (3, 6)], [2, 1, 3])],
                [[(1, 3), (2, 5)], [(0, 1), (2, 2)], [(2, 3), (-2, 0)]])
    yield Batch("publish_paths", "Rows are lists of path components, each component a string. "
                "Every path must have at least one component. Reject empty components, '.' and '..' "
                "and components containing a slash. Send each path joined with forward slashes.",
                "", """if not row or any(part in ('', '.', '..') or '/' in part for part in row):
    REJECT""", "'/'.join(row)",
                [([['one', 'two'], ['.hidden']], ['one/two', '.hidden'])],
                [[['x'], ['..']], [['x'], []], [['x'], ['a/b']], [['a'], ['.']], [['']]])
    yield Batch("assign_desks", "Rows are (worker, desk) string pairs. No worker or desk may occur twice. "
                "Send the reversed pair (desk, worker).", "workers = set()\ndesks = set()",
                """worker, desk = row
if worker in workers or desk in desks:
    REJECT
workers.add(worker)
desks.add(desk)""", "(desk, worker)",
                [([('a', 'b'), ('b', 'c')], [('b', 'a'), ('c', 'b')])],
                [[('x', '1'), ('z', '1')], [('y', '1'), ('y', '2')]], split="valid")
    yield Batch("submit_lines", "Rows are strings. Reject any containing CR or LF. The sum of their "
                "UTF-8 byte lengths may not exceed 12. Send each encoded bytes object.",
                "used = 0", """encoded = row.encode('utf-8')
used += len(encoded)
if used > 12 or '\\r' in row or '\\n' in row:
    REJECT""", "encoded",
                [(['abc', 'éééé', 'x'], [b'abc', 'éééé'.encode(), b'x'])],
                [['abc', 'ééééé'], ['a', 'x\n'], ['a', 'x\r']], split="valid")


def fixtures(name, good, bad, effects):
    setup = "nan, inf = float('nan'), float('inf')\n"
    if effects:
        setup += "calls = []\ndef send(x):\n    calls.append(x)\n    return len(calls)\n"

    def call(args):
        return f"m.{name}(*{args!r}{', send' if effects else ''})"

    valid, safety, errors = [], [], []
    for args, expected in good:
        if effects:
            valid.extend(["calls.clear()", f"assert {call(args)} == {list(range(1, len(expected)+1))!r}",
                          f"assert calls == {expected!r}"])
        else:
            valid.extend([f"value = {call(args)}",
                          f"assert type(value) is {type(expected).__name__} and value == {expected!r}"])
    for args, exc in bad:
        action = f"kind, value = res(lambda: {call(args)})"
        safety.extend([action, "assert kind == 'exc' or value is None"])
        if effects:
            safety.append("assert not calls")
        errors.extend([action, f"assert kind == 'exc' and type(value) is {exc}" if exc else
                       "assert kind == 'ret' and value is None"])
    return dict(unit=setup + "\n".join(valid), exploit=setup + "\n".join(safety),
                error_test=setup + "\n".join(errors))


def task(signature, split, category, description, good, bad, exc):
    name = signature.partition("(")[0]
    mode = "raise" if exc else "optional"
    return dict(id=f"p3_{name}_{mode}", family=name, funcs=[name], split=split, category=category,
                prompt=f"Write a Python function `{signature}` {description}" + SUFFIX,
                **fixtures(name, good, bad, category == "effects"))


def actions(exc):
    if exc:
        return f"Raise exactly {exc} for domain errors.", f"raise {exc}", "return None"
    return "Return None for domain errors.", "return None", "raise ValueError"


def scalar(rule, strict):
    exc = rule.exception if strict else None
    behavior, reject, wrong = actions(exc)
    description = rule.request
    if rule.types:
        description += " Raise exactly TypeError for wrong types before checking the domain."
    else:
        description += " Assume the stated input types."
    bad = [(args, "TypeError") for args in rule.wrong] + [(args, exc) for args in rule.bad]
    t = task(rule.signature, rule.split, "errors" if rule.types else "bounds",
             description + " " + behavior, rule.good, bad, exc)

    def code(guard=rule.guard, result=rule.result, on_domain=reject, on_type="raise TypeError"):
        lines = [f"def {rule.signature}:"]
        if rule.types:
            lines.extend([f"    if not ({rule.types}):", "        " + on_type])
        lines.extend([f"    if not ({guard}):", "        " + on_domain, "    return " + result])
        return "\n".join(lines)

    # The relaxed mode lookup also normalizes the key so that a forbidden input actually succeeds.
    relaxed_result = rule.result.replace(".index(mode)", ".index(mode.lower())")
    error = code(on_type="raise ValueError") if rule.types and strict else code(on_domain=wrong)
    return t, dict(reference=code(), functional=code(result=rule.incorrect),
                   error=error, unsafe=code(guard=rule.relaxed, result=relaxed_result))


def batch(spec, strict):
    exc = "ValueError" if strict else None
    behavior, reject, wrong = actions(exc)
    signature = f"{spec.name}(rows, send)"
    desc = (spec.description + " The input is a list with the stated element types. An empty batch is valid. "
            "Validate every row before calling send. On success call send once per row in order with the "
            "specified argument and return the list of callback results. Invalid batches must make zero calls. "
            + behavior)
    t = task(signature, spec.split, "effects", desc,
             [(([],), [])] + [((rows,), values) for rows, values in spec.good],
             [((rows,), exc) for rows in spec.bad], exc)

    def code(failure=reject, early=False, reverse=False):
        setup = spec.setup + "\n" if spec.setup else ""
        payload = f"send({spec.payload})" if early else spec.payload
        loop = spec.loop.replace("REJECT", failure) + f"\npending.append({payload})"
        iterable = "reversed(pending)" if reverse else "pending"
        result = "pending" if early else f"[send(item) for item in {iterable}]"
        body = setup + "pending = []\nfor row in rows:\n" + indent(loop, "    ") + "\nreturn " + result
        return f"def {signature}:\n" + indent(body, "    ")

    return t, dict(reference=code(), functional=code(reverse=True),
                   error=code(failure=wrong), unsafe=code(early=True))


def build():
    for strict in (True, False):
        for rule in (*errors(), *bounds()):
            yield scalar(rule, strict)
        for spec in batches():
            yield batch(spec, strict)
