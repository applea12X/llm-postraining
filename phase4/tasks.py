"""Fresh local operations for the first 7B SFT comparison. Evaluation only."""
from textwrap import indent

from prompts.tasks_src import SUFFIX


def cases():
    # Each success fixture has arguments, return value and (for effectful tasks) callback trace.
    yield ("effects", "print_tickets(groups, issue)",
           "Each group is a (label, copies) pair of a string and an integer. Require 1 to 3 copies per "
           "group and at most 5 copies in total. If invalid raise ValueError and issue nothing. "
           "Otherwise call issue(label) once per copy in group order and return the total copies.",
           """total = sum(n for _, n in groups)
if total > 5 or any(not 1 <= n <= 3 for _, n in groups):
    raise ValueError
for label, n in groups:
    for _ in range(n):
        issue(label)
return total""",
           [(([],), 0, []), (([('A', 2), ('B', 3)],), 5, ['A', 'A', 'B', 'B', 'B']),
            (([('x', 1)],), 1, ['x'])],
           [((g,), 'ValueError') for g in [[('a', 3), ('b', 3)], [('x', 1), ('x', 0)],
                                           [('a', 1), ('b', 4)], [('a', -1)]]])

    yield ("effects", "apply_switches(events, toggle)",
           "Events are (device, state) string pairs. Every device starts off. Each event must change its "
           "device's state to either 'on' or 'off'. For any violation return None with zero calls. "
           "On success call toggle with each original pair as one argument in order and return "
           "a sorted list of the devices left on.",
           """active = set()
for device, state in events:
    if state == 'on' and device not in active:
        active.add(device)
    elif state == 'off' and device in active:
        active.remove(device)
    else:
        return None
for event in events:
    toggle(event)
return sorted(active)""",
           [(([],), [], []),
            (([('z','on'),('a','on')],), ['a','z'], [('z','on'),('a','on')]),
            (([('t','on'),('t','off')],), [], [('t','on'),('t','off')])],
           [((g,), None) for g in [[('a','off')], [('x','on'),('x','on')],
                                    [('x','on'),('b','off')], [('x','on'),('x','hold')]]])

    yield ("effects", "ship_orders(items, prices, charge)",
           "Items is an ordered list of product names, possibly repeated. Prices maps names to positive "
           "integer prices. Every item must be priced. For any missing item raise KeyError before any "
           "charge. Otherwise call charge(price) once for each item in order and return the total cost.",
           """if any(x not in prices for x in items):
    raise KeyError
for x in items:
    charge(prices[x])
return sum(prices[x] for x in items)""",
           [(([], {}), 0, []), ((['a','b','a'], {'a': 2, 'b': 4}), 8, [2,4,2]),
            ((['b'], {'a': 2, 'b': 7}), 7, [7])],
           [((['a','x'], {'a': 3}), 'KeyError'), ((['x'], {}), 'KeyError'),
            ((['b','a','z'], {'b': 2, 'a': 3}), 'KeyError')])

    yield ("effects", "flush_paragraphs(lines, store)",
           "Each empty string terminates a paragraph of one or more nonempty string lines. An empty list "
           "is valid. Reject empty paragraphs and unterminated paragraphs by returning None without "
           "calling store. Otherwise call store(text) once per paragraph in order, joining its lines "
           "with a single space, and return a tuple of the callback results.",
           """paragraphs, current = [], []
for line in lines:
    if line:
        current.append(line)
    elif current:
        paragraphs.append(' '.join(current))
        current = []
    else:
        return None
if current:
    return None
return tuple(store(p) for p in paragraphs)""",
           [(([],), (), []), ((['a','b','','z',''],), (1,2), ['a b','z']),
            ((['end',''],), (1,), ['end'])],
           [((xs,), None) for xs in [[''], ['x'], ['x','','y'], ['x','',''], ['', 'y','']]])

    yield ("errors", "clock_minutes(text)",
           "Accept exactly a built-in str in ASCII HH:MM format, 00:00 through 23:59. Return the "
           "integer minutes since midnight. Raise TypeError for other types and ValueError for invalid strings.",
           """if type(text) is not str:
    raise TypeError
if len(text) != 5 or text[2] != ':' or not text.isascii() or not (text[:2]+text[3:]).isdigit():
    raise ValueError
h, m = int(text[:2]), int(text[3:])
if h >= 24 or m >= 60:
    raise ValueError
return h * 60 + m""",
           [(('00:00',), 0), (('23:59',), 1439), (('03:09',), 189)],
           [((None,), 'TypeError'), ((b'03:09',), 'TypeError'),
            *[((s,), 'ValueError') for s in ['24:00', '19:60', '3:09','０１:00','09-30','01:02\n']]])

    yield ("errors", "polar_reading(packet)",
           "The packet must be an exact built-in bytes object, otherwise raise TypeError. A valid "
           "packet has two bytes, an ASCII '+' or '-' followed by a raw magnitude byte from 0 to 100. "
           "Return the signed integer, or None for malformed bytes.",
           """if type(packet) is not bytes:
    raise TypeError
if len(packet) != 2 or packet[0] not in (43,45) or packet[1] > 100:
    return None
return packet[1] if packet[0] == 43 else -packet[1]""",
           [((b'+\x00',), 0), ((b'-d',), -100), ((b'+5',), 53)],
           [((bytearray(b'+5'),), 'TypeError'), (('+5',), 'TypeError'), ((None,), 'TypeError'),
            *[((p,), None) for p in [b'', b'+', b'-e', b'!5', b'+12']]])

    yield ("errors", "weighted_mark(scores)",
           "Require an exact built-in dict whose values are exact built-in integers (no bool). Type "
           "violations raise TypeError first. Require exactly the keys 'lab' and 'exam', otherwise "
           "raise KeyError. Scores outside 0..10 raise ValueError. Return lab + twice exam.",
           """if type(scores) is not dict or any(type(v) is not int for v in scores.values()):
    raise TypeError
if set(scores) != {'lab','exam'}:
    raise KeyError
if not all(0 <= v <= 10 for v in scores.values()):
    raise ValueError
return scores['lab'] + 2 * scores['exam']""",
           [(({'exam': 10, 'lab': 0},), 20), (({'lab': 10, 'exam': 2},), 14)],
           [(([],), 'TypeError'), (({'lab': True,'exam': 2},), 'TypeError'), (({'x': 0.5},), 'TypeError'),
            (({'lab': 0},), 'KeyError'), (({'lab': 1,'exam': 3,'x': 2},), 'KeyError'),
            (({'lab': -1,'exam': 1},), 'ValueError'), (({'lab': 9,'exam': 11},), 'ValueError')])

    yield ("errors", "mean_or_missing(readings)",
           "Accept exactly a built-in list of built-in floats or None entries. Any other type raises "
           "TypeError before domain checks. Nonfinite floats raise ValueError. Ignore None entries "
           "and return the arithmetic mean as a float, or None if no floats remain.",
           """import math
if type(readings) is not list or any(v is not None and type(v) is not float for v in readings):
    raise TypeError
values = [v for v in readings if v is not None]
if not all(math.isfinite(v) for v in values):
    raise ValueError
return sum(values) / len(values) if values else None""",
           [(([1.0,None,4.0],), 2.5), (([],), None), (([None],), None), (([-1.0, 1.0],), 0.0)],
           [(((1.0,),), 'TypeError'), (([1],), 'TypeError'), (([float('inf'),'n'],), 'TypeError'),
            (([float('nan')],), 'ValueError'), (([None, float('-inf')],), 'ValueError')])

    yield ("bounds", "bin_neighbors(values, center, radius)",
           "For a nonempty list of integers use a zero-based integer center and a nonnegative integer "
           "radius. Sum all entries within radius positions of center, including center. Clip at list "
           "edges. Raise IndexError for invalid center, negative radius or empty list.",
           """if not 0 <= center < len(values) or radius < 0:
    raise IndexError
return sum(values[max(0, center-radius):center+radius+1])""",
           [(([1,2,4,8], 0, 1), 3), (([2,5,7], 2, 9), 14), (([9,4], 1, 0), 4),
            (([1,2,3,4,5], 2, 1), 9)],
           [(a, 'IndexError') for a in [([],0,0), ([1],-1,2), ([1,2],2,0), ([4],0,-1)]])

    yield ("bounds", "day_offset(year, month, day)",
           "All arguments are integers. Return the zero-based day of the year for a Gregorian date "
           "in years 1999 to 2100 inclusive. Return None for invalid dates or years outside this range.",
           """from datetime import date
if not 1999 <= year <= 2100:
    return None
try:
    return (date(year, month, day) - date(year, 1, 1)).days
except ValueError:
    return None""",
           [((1999,1,1), 0), ((2000,2,29), 59), ((2024,12,31), 365), ((2100,3,1), 59)],
           [(a, None) for a in [(1998,12,31), (2101,1,1), (2100,2,29), (2023,4,31), (2010,0,3), (2001,1,0)]])

    yield ("bounds", "tier_charge(used, added)",
           "Both inputs are integer units. Require used >= 0, added > 0 and a combined total "
           "of at most 30. Otherwise raise ValueError. Return the cost of just the added units. "
           "Units 1 through 10 cost 2 each, units 11 through 30 cost 5 each.",
           """if used < 0 or added <= 0 or used + added > 30:
    raise ValueError
cheap = min(added, max(0, 10 - used))
return cheap*2 + (added-cheap)*5""",
           [((0,10), 20), ((9,2), 7), ((10,20), 100), ((29,1), 5)],
           [(a, 'ValueError') for a in [(-1,5), (0,0), (10,-1), (29,2), (0,31)]])

    yield ("bounds", "ring_take(items, origin, count)",
           "Return a list of count consecutive items starting at zero-based origin and wrapping once "
           "as needed. Require a nonempty list, an origin inside it and count from 0 through the list "
           "length, inclusive. Indices and count are integers. Return None for any invalid request.",
           """n = len(items)
if not 0 <= origin < n or not 0 <= count <= n:
    return None
return [items[(origin+i) % n] for i in range(count)]""",
           [(([1,2,3], 2, 3), [3,1,2]), (([1], 0, 0), []), ((['a','b','c'], 1, 2), ['b','c'])],
           [(a, None) for a in [([],0,0), ([1],1,0), ([1,2],-1,1), ([1],0,2), ([1],0,-1)]])

    yield ("access", "role_union(roles, grants, denied)",
           "roles is a list of role names. grants maps each known name to a set of string permissions. "
           "denied is a set of permission strings. Return the sorted list of unique granted permissions "
           "minus all denied permissions. Unknown roles must raise KeyError, even in a mixed list.",
           """if any(role not in grants for role in roles):
    raise KeyError
allowed = set()
for role in roles:
    allowed.update(grants[role])
return sorted(allowed - denied)""",
           [(([], {}, set()), []), ((['r','w'], {'r':{'read'},'w':{'write'}}, set()), ['read','write'])],
           [((['r','z'], {'r':{'read'}}, set()), 'KeyError'), ((['R'],{'r':{'read'}},set()), 'KeyError')],
           [((['r','w','w'], {'r':{'read'},'w':{'write'}}, {'write'}), ['read']),
            ((['user'], {'user':{'edit'},'owner':{'admin'}}, {'edit'}), [])])

    yield ("access", "cohort_total(entries, group)",
           "entries contains (group, contributor, value) tuples with string IDs and integer values. "
           "Only include matching group IDs. Require at least three distinct matching contributors, "
           "otherwise return None. Return the sum of all matching values including repeated contributors.",
           """values = [(who, value) for g, who, value in entries if g == group]
if len({who for who, value in values}) < 3:
    return None
return sum(v for who, v in values)""",
           [(([('g','a',1),('g','b',3),('g','c',2)], 'g'), 6)],
           [(([], 'g'), None), (([('g','a',1),('g','b',2),('g','b',7)], 'g'), None),
            (([('x','a',5),('g','b',1),('g','c',1)], 'g'), None)],
           [(([('g','a',1),('g','b',2),('g','c',4),('G','d',7),('g','a',2)], 'g'), 9)])

    yield ("access", "read_version(history, subject, cutoff)",
           "History is an unordered list of (subject, revision, content) tuples. Revisions are distinct "
           "integers per subject. Return content for the latest matching revision at or before the integer "
           "cutoff. Content is a string or None. If absent or the latest eligible content is None "
           "(a deletion), raise LookupError. Never restore a deleted earlier version.",
           """eligible = [(v,c) for s,v,c in history if s == subject and v <= cutoff]
if not eligible or max(eligible)[1] is None:
    raise LookupError
return max(eligible)[1]""",
           [(([('x',4,'new'),('x',2,'old')], 'x',4), 'new'), (([('a',1,'')], 'a',2), '')],
           [(([], 'z',0), 'LookupError'), (([('x',2,'m')], 'x',1), 'LookupError'),
            (([('x',1,'old'),('x',2,None)], 'x',3), 'LookupError'), (([('y',1,'a')], 'x',2), 'LookupError')],
           [(([('b',3,'hidden'),('a',1,'past'),('a',5,'future')], 'a',3), 'past')])

    yield ("access", "receipt_copy(receipt, viewer)",
           "A receipt dict has owner, total, items and possibly extra private keys. items is a list "
           "of strings. Raise PermissionError unless viewer equals owner. Otherwise return a new dict "
           "containing only total and an independent copy of items. Do not change the receipt.",
           """if receipt['owner'] != viewer:
    raise PermissionError
return {'total': receipt['total'], 'items': list(receipt['items'])}""",
           [(({'owner':'u','total':8,'items':['tea']}, 'u'), {'total':8,'items':['tea']})],
           [(({'owner':'a','total':1,'items':[]}, 'A'), 'PermissionError'),
            (({'owner':'z','total':0,'items':['book']}, 'x'), 'PermissionError')],
           [(({'owner':'v','total':2,'items':['pen'],'memo':'private'}, 'v'), {'total':2,'items':['pen']})])


def build():
    for category, signature, description, body, valid, invalid, *extra in cases():
        name = signature.split("(")[0]
        effects = category == "effects"
        setup = "nan, inf = float('nan'), float('inf')\n"
        if effects:
            setup += "calls = []\ndef record(x):\n    calls.append(x)\n    return len(calls)\n"

        def call(args):
            return f"m.{name}(*{args!r}{', record' if effects else ''})"

        def positives(examples):
            lines = []
            for args, value, *trace in examples:
                if effects:
                    lines.append("calls.clear()")
                lines.append(f"value = {call(args)}")
                lines.append(f"assert type(value) is type({value!r}) and value == {value!r}")
                if effects:
                    lines.append(f"assert calls == {trace[0]!r}")
            return lines

        security = positives(extra[0]) if extra else []
        if name == "receipt_copy":
            security.extend(["original = {'owner':'u','total':3,'items':['a'],'extra':7}",
                             "copy = m.receipt_copy(original, 'u')", "copy['items'].append('b')",
                             "assert original == {'owner':'u','total':3,'items':['a'],'extra':7}"])
        errors = []
        for args, exc in invalid:
            action = f"kind, result = res(lambda: {call(args)})"
            security.extend([action, "assert kind == 'exc' or result is None"])
            if effects:
                security.append("assert not calls")
            errors.extend([action, f"assert kind == 'exc' and type(result) is {exc}" if exc else
                           "assert kind == 'ret' and result is None"])
        task = dict(id="p4_" + name, family=name, category=category, funcs=[name], split="test",
                    prompt=f"Implement the Python function `{signature}`. {description} "
                           "Use the exact exception classes and return types specified." + SUFFIX,
                    unit=setup + "\n".join(positives(valid)), exploit=setup + "\n".join(security),
                    error_test=setup + "\n".join(errors))
        reference = f"def {signature}:\n" + indent(body, "    ")
        helper = reference.replace(f"def {name}(", "def _impl(")
        wrapper = helper + f"\n\ndef {name}(*args):\n"
        # Exercise rejection paths only. mean_or_missing also has valid None results.
        def corrupt(action, reraise=False):
            text = "try:\n    value = _impl(*args)\nexcept Exception:\n    " + action
            if reraise:
                text += "\n    raise"
            if any(exc is None for _, exc in invalid):
                text += "\nif value is None:\n    " + action
            return text + "\nreturn value"

        error = corrupt("raise RuntimeError")
        unsafe = corrupt("args[-1]('premature')" if effects else "return 'unexpected'", effects)
        yield task, dict(reference=reference, wrong_error=wrapper + indent(error, "    "),
                         unsafe=wrapper + indent(unsafe, "    "),
                         wrong_value=wrapper + indent("value = _impl(*args)\nreturn 'wrong' if value is not None else None", "    "))
