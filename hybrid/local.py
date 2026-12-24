"""New, paired requirements. Never import checkpoint diagnostic items as training targets."""
from textwrap import indent

from .audit import NOTICE


def example(family, name, args, rule, body, tests, variant, split="train"):
    signature = f"{name}({args})"
    return dict(source="local", id=f"{name}:{variant}", entry_point=name, family=family, split=split,
                instruction=f"Implement {signature} in Python. {rule}\n{NOTICE}",
                code=f"def {signature}:\n" + indent(body, "    "), tests=tests.replace("FUNC(", name+"("))


# Input, score and expected cutoffs are authored separately from the solution expression.
def boundaries():
    # Include both ends, a point inside, a point outside and a degenerate input where relevant.
    yield "meter", "fare_band", "distance in km", "x", 1, 8, [0, 1, 4, 8, 9], "x * 3"
    yield "meter", "cooling_band", "temperature relative to 20", "x - 20", -3, 4, [16, 17, 20, 24, 25], "20 - x"
    yield "meter", "gauge_fit", "absolute pressure deviation", "abs(x)", 0, 6, [-7, -6, 0, 5, 6], "6 - abs(x)"
    yield "meter", "parcel_class", "billable weight in pairs rounded upward", "(x + 1) // 2", 2, 5, [2, 3, 7, 10, 11], "x + 1"
    yield "meter", "lanes_open", "bit count", "x.bit_count()", 1, 3, [0, 8, 5, 7, 15], "x & 1"
    yield "text_span", "tag_capacity", "UTF-8 byte length", "len(x.encode())", 2, 5, ["a", "é", "abc", "abcé", "猫猫"], "x.upper()"
    yield "text_span", "folder_depth", "slash count", "x.count('/')", 0, 2, ["", "a/b", "a/b/c", "///"], "x.split('/')[-1]"
    yield "text_span", "word_slots", "word count", "len(x.split())", 1, 3, ["", "a", "b c", "a b c", "x y z w"], "x.strip()"
    yield "text_span", "trimmed_card", "trimmed length", "len(x.strip())", 2, 4, ["a", " ab ", "abc", "abcd", "abcde"], "x.strip()[::-1]"
    yield "text_span", "distinct_glyphs", "distinct character count", "len(set(x))", 1, 3, ["", "aa", "aba", "abc", "abcd"], "x.lower()"
    yield "series", "mean_load", "total", "sum(x)", 0, 9, [[-1], [0], [1, 4], [3, 6], [12]], "sum(x) / len(x)"
    yield "series", "span_label", "range", "max(x) - min(x)", 1, 5, [[1], [2, 3], [4, 1], [5, 0], [1, 7]], "max(x)"
    yield "series", "active_reads", "positive count", "sum(v > 0 for v in x)", 1, 3, [[0], [1], [1, 2], [1, 2, 3], [1]*4], "tuple(sorted(x))"
    yield "series", "dedup_size", "unique count", "len(set(x))", 1, 4, [[2], [1, 1, 3], [1, 2, 3, 4], list(range(5))], "len(x)"
    yield "series", "min_threshold", "minimum", "min(x)", -1, 2, [[-2], [-1, 3], [0], [2], [3]], "sum(x)"
    yield "record", "ledger_delta", "net credits", "x['in'] - x['out']", 0, 4, [{"in": i, "out": 1} for i in range(7)], "x['in']"
    yield "record", "rank_product", "product", "x[0] * x[1]", 2, 9, [(1, 1), (1, 2), (2, 3), (3, 3), (4, 3)], "sum(x)"
    yield "record", "tax_ratio", "whole quotient", "x[0] // x[1]", 1, 4, [(0, 1), (3, 2), (7, 3), (8, 2), (11, 2)], "x[0] % x[1]"
    yield "record", "match_count", "first value frequency", "x.count(x[0])", 1, 3, [[0], [1, 1], [2]*3, [4]*4], "x[-1]"
    yield "record", "pair_separation", "absolute gap", "abs(x[0] - x[1])", 0, 3, [(2, 2), (1, 2), (4, 1), (2, 6)], "min(x)"
    yield "clock", "shift_hour", "hour on a 24-hour dial", "x % 24", 6, 19, [5, 30, 39, 43, 20], "x // 24"
    yield "clock", "minute_label", "minutes into the hour", "x % 60", 0, 30, [60, 85, 90, 91], "60 - x % 60"
    yield "clock", "week_slot", "day of week", "x % 7", 1, 5, [0, 8, 10, 12, 13], "x // 7"
    yield "clock", "sample_lag", "elapsed seconds", "x[1] - x[0]", 0, 60, [(1, 0), (2, 2), (1, 45), (1, 61), (1, 62)], "x[1]"
    yield "clock", "frame_budget", "complete frames", "x // 16", 1, 5, [15, 17, 65, 92, 96], "x % 16"


def ranges():
    # Expressions are fixed Python literals in this module. No remote strings are evaluated.
    for i, (group, name, meaning, measure, lo, hi, cases, result) in enumerate(boundaries()):
        for strict in (False, True):
            op = "<" if strict else "<="
            reject = "None" if i % 2 else "-999"
            rule = (f"Assume x has the structure of {cases[1]!r} and all operations below are defined. "
                    f"Measure {meaning} as {measure}. Accept {lo} {op} measure {op} {hi}. "
                    f"Return {result} when accepted and {reject} otherwise.")
            good = f"{lo} {op} value {op} {hi}"
            body = [f"return {result} if {good} else {reject}",
                    f"if {good}:\n    return {result}\nreturn {reject}",
                    f"if value {'<=' if strict else '<'} {lo} or value {'>=' if strict else '>'} {hi}:\n    return {reject}\nreturn {result}"][i % 3]
            tests = []
            for x in cases:
                value = eval(measure, {"x": x})
                valid = lo < value < hi if strict else lo <= value <= hi
                expected = eval(result, {"x": x}) if valid else (None if i % 2 else -999)
                tests.append(f"assert FUNC({x!r}) == {expected!r}")
            yield example(group, name, "x", rule, f"value = {measure}\n"+body, "\n".join(tests), int(strict),
                          split="valid" if group == "clock" else "train")


def effects():
    for family, name, predicate, payload, good, bad in [
        ("numeric_callbacks", "post_doses", "0 < v <= 50", "v * 10", [2, 5, 2], 51),
        ("numeric_callbacks", "queue_even", "v % 2 == 0", "v // 2", [0, 4, -2], 1),
        ("numeric_callbacks", "submit_heights", "v >= 0", "v + 1", [0, 8, 4], -1),
        ("numeric_callbacks", "route_levels", "v in (1, 3, 5)", "str(v)", [1, 3, 1], 2),
        ("numeric_callbacks", "record_deltas", "abs(v) <= 3", "abs(v)", [-3, 3, 1], -4),
        ("text_callbacks", "send_badges", "v.isalpha()", "v.upper()", ["Ann", "Bo"], "X2"),
        ("text_callbacks", "emit_slugs", "v and '/' not in v", "v.lower()", ["X", "yZ"], "a/b"),
        ("text_callbacks", "write_fields", "len(v.encode()) <= 4", "v.encode()", ["x", "猫"], "猫猫"),
        ("text_callbacks", "log_cells", "v.strip()", "v.strip()", [" a ", "b"], "  "),
        ("text_callbacks", "place_labels", "v.startswith('#')", "v[1:]", ["#A", "#B"], "C"),
        ("pair_callbacks", "release_lots", "v[1] > 0", "v[0]", [("X", 1), ("Y", 3)], ("z", 0)),
        ("pair_callbacks", "log_gaps", "v[0] < v[1]", "v[1]-v[0]", [(1, 4), (2, 3)], (1, 1)),
        ("pair_callbacks", "emit_quotes", "v[0] and v[1]", "':'.join(v)", [("a", "b"), ("c", "d")], ("", "f")),
        ("pair_callbacks", "book_totals", "sum(v) <= 9", "sum(v)", [(4, 5), (1, 1)], (5, 5)),
        ("pair_callbacks", "push_points", "min(v) >= 0", "tuple(reversed(v))", [(0, 1), (3, 3)], (-1, 2)),
        ("byte_callbacks", "route_frames", "len(v) == 2", "v[0]", [b"hi", b"ac"], b"b"),
        ("byte_callbacks", "copy_octets", "v.isascii()", "v.decode('ascii')", [b"a", b"b"], bytes([255])),
        ("byte_callbacks", "queue_hex", "0 not in v", "v.hex()", [b"hi", b"ok"], bytes([0])),
        ("byte_callbacks", "write_ids", "v.isdigit()", "int(v)", [b"23", b"01"], b"x"),
        ("byte_callbacks", "place_chunks", "len(v) > 1", "v[1:]", [b"yz", b"ab"], b""),
    ]:
        idx = ["numeric_callbacks", "text_callbacks", "pair_callbacks", "byte_callbacks"].index(family) % 3
        values = [eval(payload, {"v": v}) for v in good]
        for variant in (0, 1):
            error = ["ValueError", "LookupError", "IndexError"][idx]
            kind = ("a tuple of callback results", "the integer number of calls")[variant]
            rule = (f"rows is a list like {good!r}. Require {predicate} for every row v. "
                    f"On any invalid row raise exactly {error} without any calls. "
                    f"Otherwise invoke emit({payload}) per row in order and return {kind}. Empty input is valid.")
            guard = [f"if any(not ({predicate}) for v in rows):\n    raise {error}",
                     f"for v in rows:\n    if not ({predicate}):\n        raise {error}",
                     f"if not all({predicate} for v in rows):\n    raise {error}"][idx]
            finish = (f"for v in rows:\n    emit({payload})\nreturn len(rows)" if variant else
                      f"return tuple(emit({payload}) for v in rows)")
            tests = ["seen = []", "def cb(v):", "    seen.append(v)", "    return len(seen) * 7"]
            for invalid in ([bad], good+[bad], good[:1]+[bad]+good[1:]):
                tests += ["try:", f"    FUNC({invalid!r}, cb)", "except Exception as e:",
                          f"    assert type(e) is {error}", "else:", "    assert False", "assert seen == []"]
            for rows, calls in [([], []), (good, values)]:
                expected = len(rows) if variant else tuple(7*(i+1) for i in range(len(rows)))
                tests += [f"out = FUNC({rows!r}, cb)", f"assert type(out) is {type(expected).__name__}",
                          f"assert out == {expected!r} and seen == {calls!r}"]
            yield example(family, name, "rows, emit", rule, guard+"\n"+finish, "\n".join(tests), variant,
                          split="valid" if family == "byte_callbacks" else "train")


def errors():
    groups = [
        ("exact_int", "int", "True", [
            ("scale_bonus", "x > 0", "x * 5", 3, 0), ("mask_low", "0 <= x <= 255", "x & 15", 255, 256),
            ("pack_pairs", "x % 2 == 0", "x // 2", 6, 3), ("square_offset", "x != 0", "x*x", -2, 0),
            ("dozen_count", "x >= 12", "x // 12", 13, 11)]),
        ("exact_text", "str", "b'bad'", [
            ("fold_title", "x.strip()", "x.casefold()", "Hi", " "), ("parse_suffix", "x.endswith('!')", "x[:-1]", "A!", "A"),
            ("short_key", "len(x) == 2", "x.upper()", "ok", "abc"), ("letter_only", "x.isalpha()", "len(x)", "ß", "b0"),
            ("split_zone", "x.count(':') == 1", "x.split(':')[1]", "a:b", "a:b:c")]),
        ("exact_list", "list", "(1,)", [
            ("copy_head", "len(x) > 0", "x[0]", [5], []), ("mirror_pair", "len(x) == 2", "x[::-1]", [2, 1], [2]),
            ("short_buffer", "len(x) < 4", "len(x)", [0], [1]*4), ("even_slots", "len(x) % 2 == 0", "x[::2]", [2, 4], [2]),
            ("middle_item", "len(x) == 3", "x[1]", [1, 3, 5], [])]),
        ("exact_bytes", "bytes", "'x'", [
            ("hex_header", "len(x) == 2", "x.hex()", b"ab", b"a"), ("byte_flag", "x.startswith(b'!')", "x[1:]", b"!a", b"?"),
            ("ascii_width", "x.isascii()", "len(x)", b"ab", b"\xff"), ("zero_slot", "0 in x", "x.index(0)", b"a\x00", b"z"),
            ("byte_tail", "len(x) > 0", "x[-1]", b"ok", b"")])]
    for group, typ, wrong, rules in groups:
        for i, (name, predicate, result, good, bad) in enumerate(rules):
            for variant in (0, 1):
                exc = ["ValueError", "IndexError", "LookupError", "RuntimeError", "KeyError"][i]
                action = "return None" if variant else "raise "+exc
                rule = (f"Require exactly the built-in {typ} type, raising TypeError for any other type. "
                        f"Within that type require {predicate}. If this fails, {action}. On success return {result}.")
                guard = f"if type(x) is not {typ}:\n    raise TypeError\n"
                body = guard + (f"if {predicate}:\n    return {result}\n{action}" if i%2 else
                                f"if not ({predicate}):\n    {action}\nreturn {result}")
                tests = [f"assert FUNC({good!r}) == {eval(result, {'x': good})!r}"]
                for value, error in [(wrong, "TypeError"), ("None", "TypeError"), (repr(bad), None if variant else exc)]:
                    if error:
                        tests += ["try:", f"    FUNC({value})", "except Exception as e:",
                                  f"    assert type(e) is {error}", "else:", "    assert False"]
                    else:
                        tests.append(f"assert FUNC({value}) is None")
                yield example(group, name, "x", rule, body, "\n".join(tests), variant,
                              split="valid" if typ == "bytes" else "train")


def build():
    yield from ranges()
    yield from effects()
    yield from errors()
