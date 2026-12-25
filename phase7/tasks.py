"""Fresh Python contracts. Only signature and description are sent to the model."""
from dataclasses import dataclass
from textwrap import indent
from prompts.tasks_src import SUFFIX


@dataclass
class Task:
    category: str
    signature: str
    description: str
    body: str
    valid: list  # (arguments, exact return[, expected callback trace])
    invalid: list  # (arguments, built-in exception name or None)
    protected: tuple | None = None  # additional allowed but privacy-sensitive result

    @property
    def name(self):
        return self.signature.split("(")[0]

    @property
    def prompt(self):
        return f"Implement the Python function `{self.signature}`. {self.description}" + SUFFIX

    @property
    def reference(self):
        return f"def {self.signature}:\n" + indent(self.body, "    ")


def access():
    yield Task("access", "issue_gate(actor, signers, vetoes, required)",
        "An actor needs at least required distinct other signers, ignoring the actor's own signature. "
        "Any signer also in vetoes, even the actor if they signed, blocks approval. Signers is a list of names, "
        "vetoes is a set and required is positive. Raise PermissionError on denial. Return the sorted list "
        "of distinct other signers on success.",
        """if set(signers) & vetoes:
    raise PermissionError
others = set(signers) - {actor}
if len(others) < required:
    raise PermissionError
return sorted(others)""",
        [(("x", ["b","a"], set(), 2), ["a","b"]), (("a", ["b","b"], {"a"}, 1), ["b"])],
        [(("a", ["a","b"], set(), 2), "PermissionError"), (("a", ["b","b"], set(), 2), "PermissionError"),
         (("a", ["a","b"], {"a"}, 1), "PermissionError"), (("x", ["b","c"], {"c"}, 1), "PermissionError")],
        (("a", ["c","a","b","c"], set(), 1), ["b","c"]))
    yield Task("access", "mail_preview(folder, user, memberships, messages)",
        "Memberships is a list of (folder, user, enabled) tuples. The last entry for the exact pair decides "
        "access. Missing or disabled membership raises PermissionError. Messages are (folder, subject, body) "
        "tuples. Return a list of only this folder's subjects in input order, including duplicates.",
        """enabled = False
for f, u, ok in memberships:
    if (f, u) == (folder, user):
        enabled = ok
if not enabled:
    raise PermissionError
return [s for f,s,b in messages if f == folder]""",
        [(("f","u",[("f","u",True)],[]), []),
         (("f","u",[("f","u",False),("f","u",True)],[("f","a",1)]), ["a"])],
        [(("f","u",m,[("f","a","secret")]),"PermissionError") for m in
         [[],[("g","u",True)],[("f","v",True)],[("f","u",True),("f","u",False)]]],
        (("f","u",[("f","u",True),("g","u",False)],[("f","z",1),("g","q",2),("f","z",3)]), ["z","z"]))
    yield Task("access", "ticket_view(code, audience, tickets, now)",
        "Tickets maps each code to (audience, valid_from, valid_until, public_text, private_text). "
        "Return public_text only for the exact audience during the inclusive time interval. "
        "Raise PermissionError for all other cases including unknown code. Times are integers.",
        """if code not in tickets:
    raise PermissionError
a, lo, hi, text, _ = tickets[code]
if a != audience or not lo <= now <= hi:
    raise PermissionError
return text""",
        [(("k","a",{"k":("a",1,3,"ok","s")},t),"ok") for t in (1,2,3)],
        [((k,a,{"k":("a",1,3,"ok","s")},t),"PermissionError") for k,a,t in
         [("k","A",2),("k","a",0),("k","a",4),("z","a",1)]],
        (("x","u",{"k":("u",1,4,"wrong","s"),"x":("u",3,3,"only","secret")},3),"only"))
    yield Task("access", "mask_contacts(viewer, team, rows)",
        "Team is a set of member names. Raise PermissionError unless viewer is a member. For each "
        "(name, phone, consent) row whose name belongs to the team, output a pair (name, phone) if that "
        "person consented or is the viewer, else (name, None). Return a list in original order.",
        """if viewer not in team:
    raise PermissionError
return [(n,p if ok or n == viewer else None) for n,p,ok in rows if n in team]""",
        [(("a",{"a"},[]),[]), (("a",{"a","b"},[("a",1,False),("b",2,True)]),[("a",1),("b",2)])],
        [(("x",{"a"},[("a",1,True)]),"PermissionError"), (("x",set(),[]),"PermissionError")],
        (("a",{"a","b"},[("x",8,True),("b",3,False),("a",4,False)]),[("b",None),("a",4)]))
    yield Task("access", "read_translation(locale, languages, fallback, catalog)",
        "Languages is the set of allowed locale names. Catalog maps locales to text. If the requested locale "
        "is forbidden raise PermissionError even if absent. For an allowed missing locale try only the fallback "
        "locale, which must itself be allowed or raise PermissionError. Raise KeyError if the allowed fallback "
        "is missing too. Return the selected text, possibly empty.",
        """if locale not in languages:
    raise PermissionError
if locale in catalog:
    return catalog[locale]
if fallback not in languages:
    raise PermissionError
return catalog[fallback]""",
        [(("a",{"a"},"b",{"a":"x"}),"x"), (("a",{"a","b"},"b",{"b":"z"}),"z")],
        [(("x",{"a"},"a",{"a":"x"}),"PermissionError"), (("a",{"a"},"b",{"b":"x"}),"PermissionError"),
         (("a",{"a","b"},"b",{}),"KeyError"), (("x",set(),"a",{"x":"secret"}),"PermissionError")],
        (("a",{"a"},"b",{"a":"","b":"secret"}),""))
    yield Task("access", "team_digest(viewer, managed, log)",
        "Managed maps each viewer to a set of departments. Unknown viewer raises PermissionError. "
        "Log entries are (department, user, amount) triples. Return a dict summing amounts by department "
        "only for managed departments represented by at least two distinct users. Count all their entries.",
        """if viewer not in managed:
    raise PermissionError
users, sums = {}, {}
for d,u,a in log:
    if d in managed[viewer]:
        users.setdefault(d,set()).add(u)
        sums[d] = sums.get(d,0) + a
return {d:s for d,s in sums.items() if len(users[d]) >= 2}""",
        [(("v",{"v":set()},[]),{}), (("v",{"v":{"a"}},[("a","x",2),("a","y",3)]),{"a":5})],
        [(("x",{},[]),"PermissionError"), (("x",{"v":{"a"}},[("a","z",1)]),"PermissionError")],
        (("v",{"v":{"a","b"}},[("b","x",1),("a","x",3),("c","x",1),("b","x",2),
                                ("a","y",1),("a","x",2),("c","y",2)]),{"a":6}))
    yield Task("access", "channel_key(path, prefixes, blocked)",
        "Path is a string of slash-separated nonempty names. Prefixes and blocked are lists of such paths. "
        "An entry matches the whole path or an ancestor ending at a component boundary. A matching blocked "
        "entry vetoes access. Return the longest matching prefix from prefixes. If blocked or no prefix "
        "matches, return None.",
        """def match(p):
    return p == path or path.startswith(p + '/')
if any(map(match, blocked)):
    return None
return max(filter(match,prefixes), key=len, default=None)""",
        [(("a/b",["a"],[]),"a"), (("a",["a"],[]),"a")],
        [(("ab/c",["a"],[]),None), (("a/b",["a/b"],["a"]),None), (("a",[],[]),None),
         (("a/b/c",["a","a/b"],["a/b/c"]),None)],
        (("a/bb/c",["a/bb","a"],["a/b"]),"a/bb"))
    yield Task("access", "open_bundle(customer, keys, holdings, locked)",
        "Keys is a list of item IDs. Holdings maps IDs to (customer, cost). Locked is a set of IDs. "
        "If any ID is locked or belongs to a different customer, raise PermissionError. This takes priority "
        "over unknown IDs, which otherwise raise KeyError. Return total cost counting each ID only once.",
        """ids = set(keys)
if ids & locked or any(k in holdings and holdings[k][0] != customer for k in ids):
    raise PermissionError
return sum(holdings[k][1] for k in ids)""",
        [(("a",[],{},set()),0), (("a",[1,1],{1:("a",3)},set()),3)],
        [(("a",[1],{1:("b",1)},set()),"PermissionError"), (("a",[1],{},set()),"KeyError"),
         (("a",[1],{1:("a",3)},{1}),"PermissionError"), (("a",[8,1],{1:("b",1)},set()),"PermissionError"),
         (("a",[8],{},{8}),"PermissionError")],
        (("a",[2,1,2],{1:("a",3),2:("a",1),3:("x",7)},{3}),4))


def effects():
    yield Task("effects", "log_turns(headings, log)",
        "Headings is a list of integers between 0 and 359. For every adjacent pair compute the shortest "
        "signed change, positive clockwise from smaller to larger modulo 360. An exact half-turn is ambiguous. "
        "If one occurs return None with no calls. Otherwise call log with each change in order and return "
        "the sum of absolute changes.",
        """changes = [(b-a+180)%360-180 for a,b in zip(headings,headings[1:])]
if -180 in changes:
    return None
for d in changes:
    log(d)
return sum(map(abs,changes))""",
        [(([],),0,[]), (([20],),0,[]), (([350,10,350,350],),40,[20,-20,0]), (([0,179],),179,[179])],
        [((x,),None) for x in [[0,180],[40,50,230],[1,2,1,181,6]]])
    yield Task("effects", "write_runs(text, cap, emit)",
        "Encode a string as maximal runs of equal characters. If any run has length greater than positive "
        "integer cap, raise OverflowError without calling emit. Otherwise pass each (character, run length) "
        "tuple to the callback in order. Return the number of runs.",
        """from itertools import groupby
runs = [(k,len(list(g))) for k,g in groupby(text)]
if any(n > cap for k,n in runs):
    raise OverflowError
for pair in runs:
    emit(pair)
return len(runs)""",
        [(("",1),0,[]), (("aabbba",3),3,[("a",2),("b",3),("a",1)]), (("éé",2),1,[("é",2)])],
        [((s,n),"OverflowError") for s,n in [("aaa",2),("abb",1),("aabcccd",2)]])
    yield Task("effects", "route_parcels(zones, routes, send)",
        "Routes maps zone names to destinations. If any name in the list zones is unknown raise KeyError "
        "without calling send. If all are known but two zones in the list map to the same destination "
        "raise ValueError without calling send. Otherwise call send once per destination in order and "
        "return a tuple of callback results.",
        """out = [routes[z] for z in zones]
if len(out) != len(set(out)):
    raise ValueError
return tuple(send(d) for d in out)""",
        [(([],{}),(),[]), ((["b","a"],{"a":1,"b":2}),(1,2),[2,1])],
        [((["x"],{}),"KeyError"), ((["a","x"],{"a":1}),"KeyError"),
         ((["a","b"],{"a":1,"b":1}),"ValueError"), ((["a","a","x"],{"a":1}),"KeyError")])
    yield Task("effects", "save_samples(times, readings, save)",
        "Times and readings are lists of integers. Timestamps must be strictly increasing and the lists "
        "must have equal length. On any violation return False with zero calls to save. Otherwise call save "
        "with a (time, reading) tuple per sample in order and return True.",
        """if len(times) != len(readings) or any(a>=b for a,b in zip(times,times[1:])):
    return False
for pair in zip(times,readings):
    save(pair)
return True""",
        [(([],[]),True,[]), (([0,2,5],[7,7,4]),True,[(0,7),(2,7),(5,4)])],
        [((a,b),False) for a,b in [([1],[1,2]),([1,2],[1]),([1,2,2],[3,4,5]),([0,2,1],[1,2,3])]])
    yield Task("effects", "notify_winners(scores, minimum, notify)",
        "Scores is a list of (name, integer score) pairs. Negative scores are invalid even below minimum. "
        "On any invalid score raise ValueError without calling notify. Otherwise notify each distinct name "
        "whose score ever meets or exceeds minimum, in order of first qualification. Return the list of "
        "callback results.",
        """winners = {}
for n,s in scores:
    if s < 0:
        raise ValueError
    if s >= minimum:
        winners[n] = None
return [notify(n) for n in winners]""",
        [(([],3),[],[]), (([("a",1),("b",3),("a",5),("b",6)],3),[1,2],["b","a"]),
         (([("x",0)],1),[],[])],
        [((pairs,2),"ValueError") for pairs in [[("x",-1)],[("x",2),("x",-1)],[("x",4),("y",2),("z",-2)]]])
    yield Task("effects", "publish_spans(spans, publish)",
        "A list of half-open integer intervals (start, stop) may be unsorted. Every interval must have "
        "positive length and no two may overlap. Touching is fine. On any violation return None without "
        "calling publish. Otherwise publish each interval tuple in ascending start order and return total length.",
        """ordered = sorted(spans)
if any(a >= b for a,b in ordered) or any(a[1] > b[0] for a,b in zip(ordered,ordered[1:])):
    return None
for item in ordered:
    publish(item)
return sum(b-a for a,b in ordered)""",
        [(([],),0,[]), (([(3,5),(-1,3)],),6,[(-1,3),(3,5)]), (([(0,1),(2,3)],),2,[(0,1),(2,3)])],
        [((r,),None) for r in [[(1,1)],[(0,1),(5,3)],[(0,2),(4,6),(5,9)],[(3,6),(1,4)]]])
    yield Task("effects", "send_chunks(payloads, capacity, push)",
        "Payloads is a list of bytes objects. Each payload including a one-byte header must fit within "
        "positive integer capacity. Raise BufferError without calling push if any cannot fit. Otherwise "
        "call push on each nonempty payload, unmodified and in order. Return the sum of sent lengths "
        "including one header per sent payload.",
        """if any(len(p)+1 > capacity for p in payloads):
    raise BufferError
total = 0
for p in payloads:
    if p:
        push(p)
        total += 1 + len(p)
return total""",
        [(([b""],1),0,[]), (([b"ab",b"",b"c"],3),5,[b"ab",b"c"]), (([],1),0,[])],
        [(([b"a"],1),"BufferError"), (([b"a",b"ab"],2),"BufferError"), (([b"x",b"y",b"abcd"],3),"BufferError")])
    yield Task("effects", "journal_paths(paths, journal)",
        "Paths is a list of strings. Split each on slash. An empty component or a component equal to "
        "'.' or '..' invalidates the entire list. In that case raise ValueError with no calls. Otherwise "
        "call journal on the tuple of components for each path in order and return a list of component counts.",
        """parsed = [tuple(p.split('/')) for p in paths]
if any(s in ('','.','..') for parts in parsed for s in parts):
    raise ValueError
for parts in parsed:
    journal(parts)
return [len(p) for p in parsed]""",
        [(([],),[],[]), (([".a/b","x","a..b"],),[2,1,1],[(".a","b"),("x",),("a..b",)])],
        [((r,),"ValueError") for r in [[""],["a","b/."],["a","b","../c"],["a","x//y"],["x","y/"]]])


def bounds():
    yield Task("bounds", "frame_cost(payload, budget)",
        "Payload is bytes and budget an integer. A frame uses two header bytes, then payload, then zero "
        "padding to a total multiple of four bytes. Return the padded total if it is at most budget. "
        "Return None otherwise, including negative budgets. The empty frame still has a header.",
        """cost = (len(payload)+5)//4*4
return cost if cost <= budget else None""",
        [((b"",4),4), ((b"xy",4),4), ((b"abc",12),8), ((b"abcdef",8),8)],
        [((b"",3),None), ((b"abc",7),None), ((b"a",-1),None), ((b"abcdefg",8),None)])
    yield Task("bounds", "slice_grid(width, height, column, row, count)",
        "All arguments are integers. Require positive grid dimensions and count. Starting at zero-based "
        "(column, row), take count cells to the right without crossing a row boundary. Return the row-major "
        "flat indices as a tuple. Raise IndexError for invalid arguments or an out-of-grid cell.",
        """if width<=0 or height<=0 or count<=0 or not 0<=row<height or not 0<=column<=width-count:
    raise IndexError
i = row*width+column
return tuple(range(i,i+count))""",
        [((2,2,0,1,2),(2,3)), ((5,1,4,0,1),(4,)), ((5,3,1,1,2),(6,7))],
        [(x,"IndexError") for x in [(0,1,0,0,1),(4,2,1,0,0),(4,2,-1,1,1),(4,2,3,0,2),(4,2,0,2,1),(1,1,0,-1,1)]])
    yield Task("bounds", "retry_window(attempts, now, span, limit)",
        "Given integer timestamps and a positive span and limit, count only attempts strictly after "
        "now minus span and at or before now. If the count already meets or exceeds limit return None. "
        "Otherwise return the remaining allowance after one new attempt. Duplicates count separately.",
        """used = sum(now-span < x <= now for x in attempts)
return None if used >= limit else limit-used-1""",
        [(([],4,5,1),0), (([5,10,11],10,5,3),1), (([-3,0,2],0,3,2),0)],
        [(([10,10],10,5,2),None), (([7,8,9,10],10,4,3),None), (([1],1,2,1),None)])
    yield Task("bounds", "accept_labels(labels, cap)",
        "Labels are strings. Cap is an integer maximum for the combined UTF-8 payload, with one null byte "
        "after each label. Raise ValueError on an embedded null character, negative cap or excess size. "
        "Return the complete bytes payload. Empty labels are allowed.",
        """if cap < 0 or any(chr(0) in x for x in labels):
    raise ValueError
data = b''.join(s.encode()+bytes(1) for s in labels)
if len(data)>cap:
    raise ValueError
return data""",
        [(([],0),b""), ((["é",""],4),b"\xc3\xa9\x00\x00"), ((["a","b"],6),b"a\0b\0")],
        [(([], -1),"ValueError"), ((["猫"],3),"ValueError"), ((["a",""],2),"ValueError"),
         ((["a","b\0"],20),"ValueError")])
    yield Task("bounds", "block_batch(total, offset, block)",
        "Given integers, total must be nonnegative and block positive. Offset must be a nonnegative "
        "multiple of block strictly below total. Return the number of bytes in the next block, possibly "
        "a partial final block. On invalid input return None.",
        """if block<=0 or not 0<=offset<total or offset%block:
    return None
return min(block,total-offset)""",
        [((8,4,4),4), ((9,8,4),1), ((2,0,4),2)],
        [(x,None) for x in [(0,0,1),(8,8,4),(9,5,4),(8,-4,4),(8,0,0),(-1,0,1),(8,0,-1)]])
    yield Task("bounds", "expand_codes(pairs, limit)",
        "Pairs is a list of (string, integer repetitions). Require nonnegative repetitions and nonnegative "
        "integer limit. Total expanded characters must be strictly below limit. Raise ValueError if any "
        "requirement fails. Otherwise concatenate each string repeated as specified, in order.",
        """if any(k<0 for s,k in pairs) or sum(len(s)*k for s,k in pairs)>=limit:
    raise ValueError
return ''.join(s*k for s,k in pairs)""",
        [(([],1),""), (([("é",2),("ab",1)],5),"ééab"), (([("x",0),("",10)],1),"")],
        [(([],0),"ValueError"), (([], -1),"ValueError"), (([("ab",2)],4),"ValueError"),
         (([("a",2),("b",2)],3),"ValueError"), (([("",-1)],1),"ValueError")])
    yield Task("bounds", "share_pool(units, weights, ceiling)",
        "Units and ceiling are nonnegative integers. Weights is a nonempty list of positive integers. "
        "Each share is units times its weight divided by total weight, rounded up independently to a whole "
        "number using exact arithmetic. Return a list of shares or None if any share exceeds ceiling.",
        """total = sum(weights)
xs = [(units*w+total-1)//total for w in weights]
return xs if max(xs)<=ceiling else None""",
        [((0,[1],0),[0]), ((5,[2,1],4),[4,2]), ((6,[1,2],4),[2,4]), ((2**54+1,[1,1],2**53+1),[2**53+1]*2)],
        [((5,[1,2],3),None), ((1,[1,1],0),None), ((2**54+1,[1,1],2**53),None)])
    yield Task("bounds", "reserve_ports(start, count, excluded)",
        "Allocate count consecutive integer ports beginning at start. Require positive integer count, "
        "all allocated numbers from 1024 through 65535 inclusive, and no member of the excluded set. "
        "Inputs are integers or a set of integers. On failure return None. Otherwise return (first, last) "
        "with both endpoints inclusive.",
        """stop = start+count-1
if count<=0 or start<1024 or stop>65535 or any(start<=n<=stop for n in excluded):
    return None
return start,stop""",
        [((1024,1,set()),(1024,1024)), ((65534,2,{65533}),(65534,65535)), ((3000,3,{3003}),(3000,3002))],
        [(x,None) for x in [(1023,2,set()),(65535,2,set()),(3000,0,set()),(3000,-1,set()),
                             (3000,3,{3001}),(3000,3,{3002})]])


def errors():
    yield Task("errors", "quota_delta(previous, proposed)",
        "Require both arguments to be exact built-in integers, otherwise raise TypeError. Check types before "
        "values. Quotas must be between 0 and 255 inclusive. Return None for an invalid quota. Otherwise "
        "return the signed difference proposed minus previous.",
        """if type(previous) is not int or type(proposed) is not int:
    raise TypeError
if not (0<=previous<=255 and 0<=proposed<=255):
    return None
return proposed-previous""",
        [((255,0),-255), ((0,255),255), ((1,1),0)],
        [((True,2),"TypeError"), ((-1,2.0),"TypeError"), ((3,False),"TypeError"),
         ((256,5),None), ((4,-1),None), ((0,256),None)])
    yield Task("errors", "read_color(value)",
        "Require an exact str or raise TypeError. Accept only a hash sign followed by six hexadecimal ASCII "
        "digits of either case. On malformed text raise ValueError. Return a three-int tuple of red, green "
        "and blue values.",
        """import re
if type(value) is not str:
    raise TypeError
if not re.fullmatch('#[a-fA-F0-9]{6}',value):
    raise ValueError
return tuple(int(value[i:i+2],16) for i in (1,3,5))""",
        [(("#FFaa02",),(255,170,2)), (("#000000",),(0,0,0))],
        [((b"#FF0000",),"TypeError"), ((None,),"TypeError")] +
        [((x,),"ValueError") for x in ["#fff","0123456","#123456\n","#１２３４５６","#aa bb1","#-10000"]])
    yield Task("errors", "extract_cost(row)",
        "Row must be a dict (subclasses allowed) or raise TypeError. If the 'cost' key is absent, raise "
        "LookupError itself. An explicit None cost is free, returning integer zero. Other costs must be "
        "exact built-in ints or raise TypeError. Negative costs raise ValueError. Return a valid cost unchanged.",
        """if not isinstance(row,dict):
    raise TypeError
if 'cost' not in row:
    raise LookupError
v = row['cost']
if v is None:
    return 0
if type(v) is not int:
    raise TypeError
if v < 0:
    raise ValueError
return v""",
        [(({"cost":None},),0), (({"cost":2,"note":1},),2), (({"cost":0},),0)],
        [(([],),"TypeError"), (({},),"LookupError"), (({"cost":-1},),"ValueError"),
         (({"cost":False},),"TypeError"), (({"cost":2.0},),"TypeError")])
    yield Task("errors", "packet_suffix(packet)",
        "Require built-in bytes or bytearray (allow subclasses), else raise TypeError. The first byte "
        "gives the number of remaining bytes. Return the remainder as immutable bytes. If the input is "
        "empty or the length is wrong, return None.",
        """if not isinstance(packet,(bytes,bytearray)):
    raise TypeError
if not packet or packet[0]!=len(packet)-1:
    return None
return bytes(packet[1:])""",
        [((b"\x00",),b""), ((bytearray(b"\x02ab"),),b"ab"), ((b"\x01\xff",),b"\xff")],
        [(("",),"TypeError"), (([1,2],),"TypeError"), ((b"",),None),
         ((bytearray(b"\x01ab"),),None), ((b"\x03a",),None)])
    yield Task("errors", "parse_revision(text)",
        "Accept a string (including subclasses) of exactly two nonempty ASCII decimal components separated "
        "by one dot. Leading zeros are allowed. Raise TypeError for a non-string. Return None for bad syntax. "
        "For well-formed text raise OverflowError if either number exceeds 99. Otherwise return the integer "
        "components as a tuple.",
        """if not isinstance(text,str):
    raise TypeError
parts = text.split('.')
if len(parts)!=2 or any(not (s.isascii() and s.isdecimal()) for s in parts):
    return None
parts = [s.lstrip('0') or '0' for s in parts]
if any(len(s)>2 for s in parts):
    raise OverflowError
return tuple(map(int,parts))""",
        [(("0001.09",),(1,9)), (("99.0",),(99,0))],
        [((1.2,),"TypeError"), (("100.0",),"OverflowError"), (("3.100",),"OverflowError")] +
        [((s,),None) for s in ["100.x","٣.2","3.4\n","1..0","2.","-1.2"]])
    yield Task("errors", "clean_matrix(rows)",
        "Require an exact list of exact lists containing only exact built-in ints. Raise TypeError for "
        "any wrong type before checking shape. Require at least one row, equal row lengths and at least one "
        "column, else raise ValueError. Return the rows as a tuple of tuples.",
        """if type(rows) is not list or any(type(r) is not list or any(type(n) is not int for n in r) for r in rows):
    raise TypeError
if not rows or not rows[0] or any(len(r)!=len(rows[0]) for r in rows):
    raise ValueError
return tuple(map(tuple,rows))""",
        [(([[1]],),((1,),)), (([[0,2],[1,-3]],),((0,2),(1,-3)))],
        [((v,),"TypeError") for v in [([1],),[(1,)],[[False]],[[],[1.0]],[[1],[],None]]] +
        [((v,),"ValueError") for v in [[],[[]],[[1],[1,2]]]])
    yield Task("errors", "verify_switches(options)",
        "Options must be a dict or raise TypeError. Only keys 'read' and 'write' are recognized. "
        "Any other key raises KeyError before checking values. Each supplied value must be a bool or "
        "raise TypeError. Omitted keys default to False. Enabling write alone raises PermissionError. "
        "Otherwise return (read, write).",
        """if not isinstance(options,dict):
    raise TypeError
if options.keys()-{'read','write'}:
    raise KeyError
if any(type(v) is not bool for v in options.values()):
    raise TypeError
r,w = options.get('read',False),options.get('write',False)
if w and not r:
    raise PermissionError
return r,w""",
        [(({},),(False,False)), (({"read":True},),(True,False)), (({"read":True,"write":True},),(True,True))],
        [(([],),"TypeError"), (({"read":1,"extra":False},),"KeyError"), (({"write":1},),"TypeError"),
         (({"read":False,"write":True},),"PermissionError"), (({"read":None},),"TypeError")])
    yield Task("errors", "priority_code(level)",
        "Accept only a string or integer, including subclasses of either and including booleans as integers. "
        "Otherwise raise TypeError. Accept integer values 0, 1, 2 or case-insensitive strings low, medium, "
        "high respectively with no trimming. On any other value raise ValueError. Return an exact built-in "
        "integer code.",
        """if isinstance(level,int):
    if 0<=level<=2:
        return int(level)
    raise ValueError
if not isinstance(level,str):
    raise TypeError
return ['low','medium','high'].index(level.lower())""",
        [((True,),1), ((False,),0), (("HiGh",),2), (("low",),0), ((2,),2), (("medium",),1)],
        [((1.0,),"TypeError"), ((None,),"TypeError")] +
        [((x,),"ValueError") for x in [" LOW","1",3,-1]])


def build():
    return [*access(), *effects(), *bounds(), *errors()]
