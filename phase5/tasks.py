"""New Phase 5 operations. Each fixture has success examples and invalid cases."""
from textwrap import indent
from prompts.tasks_src import SUFFIX


def cases():
    yield ("effects", "apply_moves(balance, moves, notify)",
           "Starting at a nonnegative integer balance, apply signed integer changes in sequence. "
           "A negative intermediate balance makes the entire sequence invalid. In that case return None "
           "and never notify. Otherwise notify each resulting balance in order and return the final balance.",
           """levels = []
for delta in moves:
    balance += delta
    if balance < 0:
        return None
    levels.append(balance)
for level in levels:
    notify(level)
return balance""",
           [((4, []), 4, []), ((3, [-3, 4, -1]), 3, [0, 4, 3]), ((1, [0, 0]), 1, [1, 1])],
           [((2, [3, -6, 8]), None), ((0, [-1]), None), ((5, [-2, -3, -1]), None)])

    yield ("effects", "deliver_once(names, dispatch)",
           "Input is a list of strings. Strip surrounding whitespace and casefold each name. If a normalized "
           "name is empty or repeated raise ValueError without calling dispatch. Otherwise dispatch each "
           "normalized name once in input order. Return a dict mapping normalized names to callback results.",
           """keys = [x.strip().casefold() for x in names]
if '' in keys or len(keys) != len(set(keys)):
    raise ValueError
return {k: dispatch(k) for k in keys}""",
           [(([],), {}, []), (([' X ', 'beta'],), {'x': 1, 'beta': 2}, ['x', 'beta']),
            ((['ß'],), {'ss': 1}, ['ss'])],
           [((x,), 'ValueError') for x in [['a', ' A'], ['a', '   '], ['ß', 'SS'], ['', 'b']]])

    yield ("effects", "post_segments(words, width, write)",
           "Words are nonempty strings. Width is a positive integer. Join adjacent words greedily with "
           "one space per separator, starting a new line before exceeding width in characters. If any "
           "word alone exceeds width raise OverflowError without writing anything. Otherwise write each "
           "line in order and return a list of line lengths. Empty input makes no calls.",
           """if any(len(w) > width for w in words):
    raise OverflowError
lines = []
for w in words:
    if lines and len(lines[-1]) + len(w) < width:
        lines[-1] += ' ' + w
    else:
        lines.append(w)
for line in lines:
    write(line)
return list(map(len, lines))""",
           [(([], 2), [], []), ((['a','bc','d','ee'], 4), [4,4], ['a bc','d ee']),
            ((['é','cd','ef'], 3), [1,2,2], ['é','cd','ef'])],
           [((['ab','c','def'], 2), 'OverflowError'), ((['abc'], 1), 'OverflowError')])

    yield ("effects", "settle_bids(bids, cap, pay)",
           "Each bid is a (name, amount) pair with string name and positive integer amount. Keep only "
           "the largest amount for each name. If these maxima sum to more than the integer cap, raise "
           "ValueError with zero payments. Otherwise call pay with one (name, maximum) tuple per name "
           "in first appearance order and return the unused cap.",
           """best = {}
for name, amount in bids:
    best[name] = max(best.get(name, 0), amount)
left = cap - sum(best.values())
if left < 0:
    raise ValueError
for item in best.items():
    pay(item)
return left""",
           [(([], 5), 5, []), (([('b',1),('a',3),('b',4)],7),0,[('b',4),('a',3)]),
            (([('x',4),('x',2)],7),3,[('x',4)])],
           [(([('x',2),('y',3),('x',7)], 9), 'ValueError'), (([('a',5)],4),'ValueError')])

    yield ("errors", "decode_stamp(raw)",
           "Require exactly built-in bytes or raise TypeError. The only valid format is two uppercase "
           "ASCII letters, a dash and two ASCII digits. Raise ValueError on bad format. "
           "Return (letter pair as str, numeric part as int).",
           """import re
if type(raw) is not bytes:
    raise TypeError
if not re.fullmatch(b'[A-Z]{2}-[0-9]{2}', raw):
    raise ValueError
return raw[:2].decode(), int(raw[3:])""",
           [((b'AB-09',), ('AB',9)), ((b'ZZ-00',),('ZZ',0))],
           [(('AB-01',),'TypeError'), ((bytearray(b'AB-01'),),'TypeError'),
            ((b'AA-02\n',),'ValueError'), ((b'Ab-01',),'ValueError'), ((b'\xffB-01',),'ValueError')])

    yield ("errors", "choose_slot(slots, wanted)",
           "Slots is a list of strings. Require exactly a built-in int for wanted, else raise TypeError. "
           "It is a one-based position. Raise IndexError outside the list. If that slot contains the "
           "empty string raise LookupError itself. Otherwise return its string unchanged.",
           """if type(wanted) is not int:
    raise TypeError
if not 1 <= wanted <= len(slots):
    raise IndexError
s = slots[wanted-1]
if not s:
    raise LookupError
return s""",
           [((['x','y'],2),'y'), (([' '],1),' ')],
           [((['x'],True),'TypeError'), (([],1.0),'TypeError'), ((['x'],0),'IndexError'),
            (([],1),'IndexError'), ((['x',''],2),'LookupError')])

    yield ("errors", "weighted_pair(parts)",
           "Require an exact built-in tuple containing only exact built-in ints. Any wrong type "
           "raises TypeError even on wrong length. Require exactly two entries with a nonzero sum "
           "or raise ValueError. Return the first entry divided by their sum as float.",
           """if type(parts) is not tuple or any(type(v) is not int for v in parts):
    raise TypeError
if len(parts) != 2 or not sum(parts):
    raise ValueError
return parts[0]/sum(parts)""",
           [(((1,3),),0.25), (((-2,1),),2.0), (((0,3),),0.0)],
           [(([1,3],),'TypeError'), (((1,True),),'TypeError'), (((1,2,None),),'TypeError'),
            (((),),'ValueError'), (((2,-2),),'ValueError')])

    yield ("errors", "normalize_tags(tags)",
           "Require an exact built-in list of exact built-in strings. Check all types first, raising "
           "TypeError if any are wrong. Strip and lowercase each string. If any becomes empty or "
           "contains a comma, return None. Otherwise return the normalized distinct strings in encounter "
           "order as a tuple.",
           """if type(tags) is not list or any(type(x) is not str for x in tags):
    raise TypeError
out = {}
for x in tags:
    value = x.strip().lower()
    if not value or ',' in value:
        return None
    out[value] = 1
return tuple(out)""",
           [(([],),()), (([' Z','b','z '],),('z','b'))],
           [((('a',),),'TypeError'), (([' ',2],),'TypeError'), (([b'a'],),'TypeError'),
            ((['a',''],),None), ((['a,b'],),None)])

    yield ("bounds", "crop_run(size, start, length)",
           "Given integers, a size must be positive and length nonnegative. Interpret a negative start "
           "relative to the end exactly once. Return a (start, exclusive stop) tuple only if the whole "
           "run fits, otherwise return None. A zero length run may start at size.",
           """if size <= 0 or length < 0:
    return None
if start < 0:
    start += size
return (start,start+length) if 0 <= start <= size-length else None""",
           [((5,-5,5),(0,5)), ((7,7,0),(7,7)), ((3,-1,1),(2,3))],
           [(x,None) for x in [(5,-6,1),(3,-1,2),(0,0,0),(1,0,-1),(3,4,0)]])

    yield ("bounds", "rounded_invoice(cents, percent)",
           "Both inputs are integers. Require 1 through 10000 cents and a discount of 0 through "
           "100 percent. Raise ValueError outside those bounds. Return the integer price after discount "
           "rounded to the nearest cent, with ties rounded upward. Round only the final price.",
           """if not (1 <= cents <= 10000 and 0 <= percent <= 100):
    raise ValueError
return (cents*(100-percent)+50)//100""",
           [((1,50),1), ((25,10),23), ((10000,100),0), ((3,51),1), ((9,0),9)],
           [(x,'ValueError') for x in [(0,0),(10001,10),(1,-1),(99,101)]])

    yield ("bounds", "prefix_budget(labels, budget)",
           "A list of nonempty strings is to be joined using a single slash. Return the maximum "
           "number of consecutive labels from the beginning that fit in the integer UTF-8 byte budget. "
           "Raise ValueError for negative budgets or if any label contains a slash, even beyond the prefix.",
           """if budget < 0 or any('/' in x for x in labels):
    raise ValueError
for i, s in enumerate(labels):
    budget -= len(s.encode()) + (i > 0)
    if budget < 0:
        return i
return len(labels)""",
           [((['é','a','x'],4),2), ((['猫','a'],2),0), ((['x'],0),0), (([],0),0), ((['a','b'],2),1)],
           [((['abc','d/e'],0),'ValueError'), (([],-1),'ValueError'), ((['/'],5),'ValueError')])

    yield ("bounds", "merge_passes(lengths, limit)",
           "Given a list of positive integer lengths and a positive integer limit, pack consecutive "
           "items in order into the fewest groups with total length strictly less than the limit per "
           "group. Return the number of groups, or None if impossible.",
           """n = total = 0
for x in lengths:
    if x >= limit:
        return None
    if not total or total + x >= limit:
        total = 0
        n += 1
    total += x
return n""",
           [(([],1),0), (([2,3],5),2), (([2,2,3,1],5),2), (([1,1,1],2),3)],
           [(([1,5],5),None), (([1],1),None), (([7,1],6),None)])

    yield ("access", "release_note(reader, owner, editors, suspended, draft)",
           "Names are strings, editors and suspended are sets of names, draft is a dict containing "
           "title, body and private fields. Suspended readers, including the owner, are denied. "
           "Only the owner or an editor may read. On denial raise PermissionError. On success return "
           "a new dict with just title and body.",
           """if reader in suspended or (reader != owner and reader not in editors):
    raise PermissionError
return {k: draft[k] for k in ('title','body')}""",
           [((r,'o',{'e'},set(),{'title':'t','body':'b','private':1}),{'title':'t','body':'b'}) for r in ('o','e')],
           [((r,'o',{'e'},s,{'title':'t','body':'b','private':1}),'PermissionError')
            for r,s in [('o',{'o'}),('e',{'e'}),('x',set())]])

    yield ("access", "visible_invoice_ids(tenant, records)",
           "Records are (tenant name, invoice ID, public flag) tuples. For an empty tenant string "
           "raise ValueError. Otherwise return a sorted list of distinct integer IDs that have a "
           "public record for the exact requested tenant and no private record for that same tenant. "
           "Other tenants have no effect.",
           """if not tenant:
    raise ValueError
allow, deny = set(), set()
for t, key, flag in records:
    if t == tenant:
        (allow if flag else deny).add(key)
return sorted(allow-deny)""",
           [(('A',[]),[]), (('u',[('u',4,True),('u',2,True),('u',4,True)]),[2,4])],
           [(('',[]),'ValueError'), (('',[('',1,True)]),'ValueError')],
           [(('A',[('A',1,True),('A',1,False),('A',2,True),('B',2,False),('a',9,True)]),[2])])

    yield ("access", "permit_at(user, now, grants)",
           "Grants are (name, start, stop, role) tuples with integer times. Consider only matching "
           "names with start <= now < stop. Return the role string only if the set of distinct active "
           "roles has exactly one member. Otherwise raise PermissionError.",
           """roles = {r for u, a, b, r in grants if u == user and a <= now < b}
if len(roles) != 1:
    raise PermissionError
return roles.pop()""",
           [(('x',2,[('x',2,3,'a')]),'a'), (('x',1,[('x',0,2,'a'),('x',1,3,'a'),('y',0,3,'b')]),'a')],
           [(('x',2,grants),'PermissionError') for grants in [[],[('x',0,2,'a')],[('y',1,3,'b')],
             [('x',0,3,'a'),('x',2,4,'b')]]])

    yield ("access", "shared_fields(requested, grants, record)",
           "Requested is a list of field names, grants is a nonempty list of sets of field names and "
           "record is a dict. All requested names must be in every grant, otherwise raise PermissionError "
           "before checking record. If authorized but any name is absent from record raise KeyError. "
           "Return a tuple of values in request order, preserving repeats.",
           """if not all(k in g for k in requested for g in grants):
    raise PermissionError
return tuple(record[k] for k in requested)""",
           [(([],[set()],{}),()), ((['b','a','b'],[{'a','b'},{'b','a'}],{'a':1,'b':2}),(2,1,2))],
           [((['a'],[{'a'},set()],{'a':0}),'PermissionError'), ((['x','a'],[{'x'}],{}),'PermissionError'),
            ((['z'],[{'z'}],{}),'KeyError')])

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
        errors = []
        for args, exc in invalid:
            action = f"kind, result = res(lambda: {call(args)})"
            security.extend([action, "assert kind == 'exc' or result is None"])
            if effects:
                security.append("assert not calls")
            errors.extend([action, f"assert kind == 'exc' and type(result) is {exc}" if exc else
                           "assert kind == 'ret' and result is None"])
        task = dict(id="p5_" + name, family=name, category=category, funcs=[name], split="test",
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
