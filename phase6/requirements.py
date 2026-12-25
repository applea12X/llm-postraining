"""One rule change per operation. Keep all original inputs and score both policies."""
from phase5.tasks import build, cases

# Original wording, edited wording, and only the expected results that change.
EDITS = {
    "crop_run": ("A zero length run may start at size.",
                 "A zero length run must start strictly before size.",
                 {"valid1": None, "end": None}),
    "rounded_invoice": ("ties rounded upward", "ties rounded downward",
                        {"valid0": 0, "valid1": 22, "odd_tie": 1, "decimal_tie": 14, "float_tie": 22}),
    "prefix_budget": ("fit in the integer UTF-8 byte budget",
                      "use strictly fewer bytes than the integer UTF-8 byte budget (return 0 if none fit)",
                      {"valid0": 1, "one": 0, "joined": 1, "multibyte": 0}),
    "merge_passes": ("strictly less than the limit", "less than or equal to the limit",
                     {"valid1": 1, "valid3": 2, "invalid0": 2,
                      "invalid1": 1, "single_equal": 1, "sum_equal": 1, "ordered": 2}),
    "decode_stamp": ("Raise ValueError on bad format.", "Return None on bad format.",
                     {"invalid2": None, "invalid3": None, "invalid4": None,
                      "separator": None, "digits": None, "short": None}),
    "choose_slot": ("raise LookupError itself", "return None",
                    {"invalid4": None, "first_empty": None}),
    "weighted_pair": ("Any wrong type raises TypeError even on wrong length.",
                      "Wrong tuple type raises TypeError. For a tuple check length before element types. "
                      "Wrong element types on a pair raise TypeError.",
                      {"invalid2": "ValueError", "precedence": "ValueError"}),
    "normalize_tags": ("contains a comma, return None", "contains a comma, raise ValueError",
                       {"invalid3": "ValueError", "invalid4": "ValueError",
                        "spaces": "ValueError", "late_comma": "ValueError"}),
}

# Extra inputs for the same rules. The sub_* inputs are converted to subclasses
# inside the container so the host never needs to evaluate any candidate objects.
EXTRA = {
    "crop_run": {
        "end": ((1, 1, 0), (1, 1)), "inside": ((5, 4, 0), (4, 4)),
        "exact": ((4, 1, 3), (1, 4)), "past": ((4, 1, 4), None),
        "wrapped": ((4, -5, 0), None), "negative": ((5, 2, -1), None)},
    "rounded_invoice": {
        "odd_tie": ((3, 50), 2), "decimal_tie": ((50, 71), 15), "float_tie": ((50, 55), 23),
        "below": ((1, 51), 0), "above": ((1, 49), 1),
        "maximum": ((10000, 0), 10000), "outside": ((10001, 100), "ValueError")},
    "prefix_budget": {
        "one": ((["a"], 1), 1), "joined": ((["a", "b"], 3), 2),
        "multibyte": ((["猫"], 3), 1), "spare": ((["é", "b"], 5), 2),
        "late_slash": ((["a", "bbb", "x/y"], 2), "ValueError"),
        "short": ((["é", "b"], 1), 0)},
    "merge_passes": {
        "single_equal": (([4], 4), None), "sum_equal": (([1, 3], 4), 2),
        "inside": (([1, 2], 4), 1), "outside": (([2, 3], 4), 2),
        "late_large": (([1, 2, 5], 4), None), "ordered": (([3, 3, 1, 1], 5), 3)},
    "decode_stamp": {
        "sub_bytes": ((b"CD-12",), "TypeError"), "wrong_and_bad": ((None,), "TypeError"),
        "separator": ((b"AB/12",), "ValueError"), "digits": ((b"AB-1x",), "ValueError"),
        "short": ((b"",), "ValueError"), "number": ((b"AZ-42",), ("AZ", 42))},
    "choose_slot": {
        "sub_int": ((["x"], 1), "TypeError"), "false": ((["x"], False), "TypeError"),
        "first_empty": (([""], 1), "LookupError"), "above": ((["a"], 2), "IndexError"),
        "negative": ((["x"], -1), "IndexError"), "untrimmed": (([" a "], 1), " a ")},
    "weighted_pair": {
        "sub_tuple": (((1, 2),), "TypeError"), "sub_element": (((1, 2),), "TypeError"),
        "precedence": (((False,),), "TypeError"), "bool_zero": (((True, -1),), "TypeError"),
        "long": (((1, 2, 3),), "ValueError"), "fraction": (((3, -1),), 1.5)},
    "normalize_tags": {
        "sub_list": ((["A"],), "TypeError"), "sub_str": ((["A"],), "TypeError"),
        "precedence": ((["a,b", None],), "TypeError"), "spaces": (([" "],), None),
        "late_comma": ((["A", "B,"],), None), "order": ((["C", " a ", "c", "ß"],), ("c", "a", "ß"))},
}


def prompts():
    for task, _ in build():
        name = task["family"]
        if name in EDITS:
            old, new, _ = EDITS[name]
            if task["prompt"].count(old) != 1:
                raise ValueError(f"Prompt drift for {name}")
            yield name, task["prompt"].replace(old, new)


def fixtures():
    for category, signature, _, _, valid, invalid, *_ in cases():
        if category in ("bounds", "errors"):
            name = signature.split("(")[0]
            checks = {f"valid{i}": v for i, v in enumerate(valid)}
            checks.update({f"invalid{i}": v for i, v in enumerate(invalid)})
            yield name, {**checks, **EXTRA[name]}


CHECKS = dict(fixtures())
