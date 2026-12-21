"""Marks: the number or letter in a tag, which a schedule row repeats. No Rhino.

    level   every one has its own number, by floor: 101, 102 ... on the first, 201 ... on the second
    letter  every type and size has a letter: A, B, C ... (no I and no O, they read as 1 and 0)
    number  every type and size has a number: 1, 2, 3 ...

A mark stays with its object: it only changes when it was never given one, when the object became another type,
or when it is typed by hand. A mark typed by hand is never changed.
"""

LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ"
SCHEMES = ("level", "letter", "number")


def letter(i):
    """0 -> A, 23 -> Z, 24 -> AA ..."""
    out = ""
    i += 1
    while i > 0:
        i, r = divmod(i - 1, len(LETTERS))
        out = LETTERS[r] + out
    return out


class Thing(object):
    """id, sig (what makes two of them the same type), level (0 = first floor), mark, by_hand, order (sort key
    for new marks)."""

    def __init__(self, id, sig, level=0, mark=None, by_hand=False, order=()):
        self.id, self.sig, self.level, self.mark = id, sig, level, mark or None
        self.by_hand, self.order = by_hand, order


def assign(things, scheme, known=None, prefix=""):
    """({id: mark}, {mark: sig}). known = {mark: sig} from last time, so a type keeps its letter while a window
    of it changes size and gets another."""
    if scheme not in SCHEMES:
        raise ValueError("Unknown marks '{}'.".format(scheme))
    return _each(things, prefix) if scheme == "level" else _by_type(things, scheme, dict(known or {}), prefix)


def _each(things, prefix):
    out, used = {}, set()
    for t in things:
        if t.by_hand and t.mark:
            out[t.id] = t.mark
            used.add(t.mark)
    fresh = []
    for t in sorted(things, key=lambda t: (t.level, t.order)):
        if t.id in out:
            continue
        if t.mark and t.mark not in used:
            out[t.id] = t.mark
            used.add(t.mark)
        else:
            fresh.append(t)          # new, or a copy that brought its original's mark along
    for t in fresh:
        base = (t.level + 1) * 100 if t.level >= 0 else 0
        n = base + 1
        while _num(prefix, n) in used:
            n += 1
        out[t.id] = _num(prefix, n)
        used.add(out[t.id])
    return out, {}


def _num(prefix, n):
    return "{}{:03d}".format(prefix, n) if n < 100 else "{}{}".format(prefix, n)


def _by_type(things, scheme, known, prefix):
    out = {}
    for t in things:
        if t.by_hand and t.mark:
            out[t.id] = t.mark
    now = {}                             # mark -> sigs of the things that carry it
    for t in things:
        if t.mark and t.id not in out:
            now.setdefault(t.mark, set()).add(t.sig)
    sig_of = {}
    for m, sigs in now.items():
        old = known.get(m)
        if old in sigs:
            sig_of[m] = old
        elif len(sigs) == 1:
            sig_of[m] = next(iter(sigs))       # the whole type changed: it keeps its letter
        else:
            sig_of[m] = min(sigs)
    by_sig = {}
    for m in sorted(sig_of, key=_order):
        by_sig.setdefault(sig_of[m], m)
    taken = set(sig_of) | set(out.values()) | set(known)
    for t in sorted(things, key=lambda t: (t.level, t.order)):
        if t.id in out:
            continue
        m = by_sig.get(t.sig)
        if m is None:                                # the letter this type had before, when nothing else has it now
            m = next((k for k in sorted(known, key=_order) if known[k] == t.sig and k not in sig_of and k not in out.values()
                      and _plain(k, scheme, prefix)), None)
            if m:
                by_sig[t.sig] = m
        if m is None:
            i = 0
            while True:
                m = prefix + (letter(i) if scheme == "letter" else str(i + 1))
                if m not in taken:
                    break
                i += 1
            taken.add(m)
            by_sig[t.sig] = m
        out[t.id] = m
    sigs = dict((t.id, t.sig) for t in things)
    table = dict(known)
    for i, m in out.items():
        table[m] = sigs[i]
    return out, table


def _plain(mark, scheme, prefix):
    """The numbering could have given this mark itself."""
    rest = mark[len(prefix):] if mark.startswith(prefix) else ""
    return rest.isdigit() if scheme == "number" else bool(rest) and all(c in LETTERS for c in rest)


def _order(mark):
    """A before B before AA; 2 before 10; 101 before 201."""
    digits = "".join(c for c in mark if c.isdigit())
    return (0, int(digits), mark) if digits else (1, len(mark), mark)


order = _order


def clashes(pairs):
    """[(mark, [ids])] of marks that stand for different things: pairs = [(id, mark, sig)]."""
    by = {}
    for i, m, sig in pairs:
        by.setdefault(m, []).append((i, sig))
    return [(m, [i for i, _ in xs]) for m, xs in sorted(by.items()) if len(set(s for _, s in xs)) > 1]
