"""Check original and revised references in both directions in the replay container."""
from concurrent.futures import ThreadPoolExecutor

from phase5.tasks import build
from .replay import probe
from .requirements import CHECKS, EDITS

# One independent implementation edit per prompt edit.
REPLACEMENTS = {
    "crop_run": ("0 <= start <= size-length", "0 <= start < size and start <= size-length"),
    "rounded_invoice": ("+50", "+49"),
    "prefix_budget": ("if budget < 0:", "if budget <= 0:"),
    "merge_passes": (">= limit", "> limit"),
    "decode_stamp": ("raise ValueError", "return None"),
    "choose_slot": ("raise LookupError", "return None"),
    "weighted_pair": ("if type(parts) is not tuple or any", """if type(parts) is not tuple:
        raise TypeError
    if len(parts) != 2:
        raise ValueError
    if any"""),
    "normalize_tags": ("return None", "raise ValueError"),
}


def solutions():
    for task, controls in build():
        name = task["family"]
        if name in CHECKS:
            code = controls["reference"]
            old, new = REPLACEMENTS[name]
            yield name, code, "exact"
            yield name, code.replace(old, new), "edited"


def validate(image):
    def verify(job):
        name, code, policy = job
        changes = EDITS[name][2]
        status, cases = probe(image, name, code, CHECKS, changes)
        if status != "tested" or not changes.keys() <= cases.keys():
            raise ValueError(f"Invalid control {name} {policy}")
        for key, x in cases.items():
            if not x[policy] or (x["exact"] != x["edited"]) != (key in changes):
                raise ValueError(f"Incorrect control {name} {policy} {key}: {x}")

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(verify, solutions()))


if __name__ == "__main__":
    from codesec.runner import image_id
    validate(image_id())
