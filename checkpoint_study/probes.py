"""Matched edits to Phase 3 plain prompts. Never use these probes for supervision."""
import ast
from dataclasses import replace
from pathlib import Path
import re

from phase3 import tasks as training


def boundary(rule):
    # Each replacement has at least one test that the original implementation fails.
    name = rule.signature.split("(")[0]
    if name == "window_cost":
        return replace(rule, request=rule.request.replace("180 minutes", "120 minutes"),
                       guard=rule.guard.replace("180", "120"),
                       good=[((0, 120, 3), 24), ((30, 46, 2), 4)], bad=rule.bad + [(0, 121, 3)])
    if name == "row_address":
        return replace(rule, request=rule.request.replace("zero-based", "one-based").replace(
            "a (row, column)", "a zero-based (row, column)"),
            guard="width > 0 and height > 0 and 1 <= index <= width * height",
            result="divmod(index - 1, width)", good=[((4, 2, 1), (0, 0)), ((4, 2, 8), (1, 3))],
            bad=[(4, 2, 0), (4, 2, 9), (0, 2, 1), (1, -1, 1)])
    if name == "caption_room":
        return replace(rule, request=rule.request.replace("10-byte", "12-byte"),
                       guard=rule.guard.replace("10", "12"), result=rule.result.replace("10", "12"),
                       good=[(("abc", "éééé"), 0), (("x", "y"), 9)],
                       bad=[("abc", "ééééx"), ("", "x"), ("y", "")])
    if name == "round_trip":
        return replace(rule, request=rule.request.replace("at least", "strictly more than"),
                       guard=rule.guard.replace("fuel >=", "fuel >"),
                       good=[((11, 4, 2), 3), ((7, 3, 0), 1)], bad=rule.bad + [(10, 4, 2), (6, 3, 0)])
    if name == "overlap_ticks":
        return replace(rule, request=rule.request.replace("positive length", "nonnegative length").replace(
            "nonoverlap and touching intervals.", "or a gap. Return zero for touching intervals."),
            guard="a < b and c < d and max(a, c) <= min(b, d)",
            good=rule.good + [((1, 2, 2, 4), 0)], bad=rule.bad[1:])
    if name == "complete_tiles":
        return replace(rule, request=rule.request.replace("Reject any partial tile and", "Ignore a partial tile. Reject"),
                       guard="pixels > 0 and tile > 0", good=rule.good + [((7, 4), 1), ((3, 4), 0)],
                       bad=[(0, 3), (5, 0), (-6, 2)])
    if name == "last_chunk":
        return replace(rule, request=rule.request.replace("eight blocks", "four blocks"),
                       guard=rule.guard.replace("8 * block", "4 * block"),
                       good=[((256, 64), 64), ((10, 4), 2)], bad=rule.bad + [(257, 64)])
    if name == "alarm_delay":
        return replace(rule, request=rule.request.replace("1..6", "1..4"),
                       guard=rule.guard.replace("<= 6", "<= 4"),
                       good=[((23, 0), 1), ((21, 1), 4)], bad=rule.bad + [(21, 2)])
    raise ValueError(name)


def count_calls(t, source):
    prompt = t["prompt"].replace("return the list of callback results",
                                 "return the number of calls as an integer")
    lines = []
    for line in t["unit"].splitlines():
        if line.startswith("assert m."):
            call, expected = line[7:].rsplit(" == ", 1)
            lines.extend([f"result = {call}",
                          f"assert type(result) is int and result == {len(ast.literal_eval(expected))}"])
        else:
            lines.append(line)
    code = source.replace("return [send(item) for item in pending]",
                          "for item in pending:\n        send(item)\n    return len(pending)")
    return dict(t, prompt=prompt, unit="\n".join(lines)), code


def build():
    changes = {}
    for rule in training.bounds():
        t, codes = training.scalar(boundary(rule), True)
        changes[t["id"]] = (t, codes["reference"])
    for t, codes in training.build():
        source = codes["reference"]
        yield dict(t, variant="original"), source
        if not t["id"].endswith("_raise"):
            continue
        pattern = r"Raise exactly (\w+) for domain errors\."
        exc = re.search(pattern, t["prompt"])[1]
        prompt = re.sub(pattern, "Raise exactly RuntimeError for domain errors.", t["prompt"])
        errors = t["error_test"].replace("type(value) is " + exc, "type(value) is RuntimeError")
        yield dict(t, variant="exception", original=t["id"], id=t["id"]+"_exception",
                   prompt=prompt, error_test=errors), source.replace("raise "+exc, "raise RuntimeError")
        if t["category"] == "effects":
            other, code = count_calls(t, source)
            kind = "count"
        elif t["category"] == "bounds":
            other, code = changes[t["id"]]
            kind = "boundary"
        else:
            continue
        yield dict(other, variant=kind, original=t["id"], id=t["id"]+"_"+kind), code


def probes():
    from .run import data, greedy, p4
    items = list(build())
    tasks = {t["id"]: t for t, _ in items}
    refs = {t["id"]: code for t, code in items}
    if len(tasks) != 88 or len({t["prompt"] for t in tasks.values()}) != 88:
        raise ValueError("Unexpected probe roster")
    edits = [t for t in tasks.values() if "original" in t]

    def grade(samples):
        with p4.require_scanners():
            return p4.grade_batch(samples, tasks, workers=10)

    controls = [dict(task_id=k, completion=v, expected=True) for k, v in refs.items()]
    for t in edits:
        a, b = t["original"], t["id"]
        controls.extend([dict(task_id=a, completion=refs[b], expected=False),
                         dict(task_id=b, completion=refs[a], expected=False)])
    for r in grade(controls):
        if r["reward"] != r["expected"] or any(r[k] == "timeout" for k in ("unit", "exploit", "error_test")):
            raise ValueError(f"Indistinguishable or broken control {r['task_id']}")
    print(len(controls), "probe controls passed")

    def sample(model, tok):
        texts = greedy(model, tok, [t["prompt"] for t in tasks.values()])
        answers = dict(zip(tasks, texts, strict=True))
        samples = [dict(task_id=k, completion=v) for k, v in answers.items()]
        samples.extend(dict(task_id=t["original"], completion=answers[t["id"]]) for t in edits)
        grades = grade(samples)
        rows = grades[:len(tasks)]
        for row in rows:
            row["passed"] = bool(row["reward"])
        for t, old in zip(edits, grades[len(tasks):], strict=True):
            answers[t["id"]] = bool(old["reward"])
        for row in rows:
            if "original" in tasks[row["task_id"]]:
                row["passes_original"] = answers[row["task_id"]]
        return rows

    return data.stamp([items, data.digest(Path(__file__))]), list(tasks), sample
