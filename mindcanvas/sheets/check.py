"""The check before printing. No Rhino: snapshot.py reads the document into a Snapshot, `run` finds what is
wrong and says it in one sentence each, worst first.

    stop    the sheet would be wrong: out of date, a callout to nowhere, two sheets with one number
    look    worth a look: a missing tag, texts that overlap, a typed cell that differs from the model
"""

STOP, LOOK = "stop", "look"


class Text(object):
    """A text on a sheet: its box on paper (inches), what it says, what it belongs to (texts of one group, like
    the two lines in a callout, may touch)."""

    def __init__(self, box, text, group=None, ref=None):
        self.box, self.text, self.group, self.ref = box, text, group, ref


class View(object):
    """A drawing on the sheets. stale: why it is out of date, or None. crop_short: its detail shows less than
    the drawing. scale / sheet_scale: as drawn / as the detail shows it."""

    def __init__(self, id, title, table=False, stale=None, scale=48, sheet_scale=None, cut_off=False, error=None):
        self.id, self.title, self.table, self.stale, self.scale = id, title, table, stale, scale
        self.sheet_scale, self.cut_off, self.error = sheet_scale, cut_off, error


class Callout(object):
    def __init__(self, on, target, says, should, ref=None):
        self.on, self.target, self.says, self.should, self.ref = on, target, says, should, ref


class Thing(object):
    """An object that a tag and a schedule row belong to. tag: its kind is tagged; tagged_on: drawings that
    carry its tag; seen_on: drawings that show it and carry tags of its kind."""

    def __init__(self, id, name, mark, sig, tag=True, tagged_on=(), seen_on=(), said=(), by_type=False):
        self.id, self.name, self.mark, self.sig, self.tag = id, name, mark, sig, tag
        self.tagged_on, self.seen_on, self.said, self.by_type = list(tagged_on), list(seen_on), list(said), by_type


class Snapshot(object):
    def __init__(self, sheets=(), views=(), callouts=(), things=(), texts=None, tables=(), blanks=(), project=None, orphans=(), lost=()):
        self.sheets = list(sheets)          # links.Sheet
        self.views = dict((v.id, v) for v in views)
        self.callouts = list(callouts)
        self.things = list(things)
        self.texts = dict(texts or {})      # sheet id -> [Text]
        self.tables = list(tables)          # (title, [(row, column, model, typed)])
        self.blanks = list(blanks)          # (title, column title, [row marks])
        self.project = dict(project or {})  # field -> text, "" when it was never filled in
        self.orphans = list(orphans)        # tags whose object is gone: (drawing id, text, ref)
        self.lost = list(lost)              # sheets a Redo didn't bring back: (name, [drawing id])


class Issue(object):
    """level, code, message, sheet id (or None), refs to select and show, fix = what `Fix` runs."""

    def __init__(self, level, code, message, sheet=None, refs=(), fix=None):
        self.level, self.code, self.message, self.sheet, self.refs, self.fix = level, code, message, sheet, list(refs), fix

    def __repr__(self):
        return "<{} {}: {}>".format(self.level, self.code, self.message)


def _names(xs, most=6):
    xs = [str(x) for x in xs]
    if len(xs) > most:
        return "{} and {} more".format(", ".join(xs[:most]), len(xs) - most)
    return xs[0] if len(xs) == 1 else "{} and {}".format(", ".join(xs[:-1]), xs[-1]) if xs else ""


def run(s):
    out = []
    out += _sheets(s)
    out += _views(s)
    out += _callouts(s)
    out += _marks(s)
    out += _tags(s)
    out += _tables(s)
    out += _texts(s)
    out += _project(s)
    order = {STOP: 0, LOOK: 1}
    return sorted(out, key=lambda i: order[i.level])


def _sheets(s):
    out = []
    by = {}
    for sh in s.sheets:
        by.setdefault(sh.number, []).append(sh)
    for n, xs in sorted(by.items(), key=lambda kv: kv[0] or ""):
        if n and len(xs) > 1:
            out.append(Issue(STOP, "sheet-number", "{} sheets are numbered {}. Rename a layout tab, or run MCRenumber.".format(
                len(xs), n), xs[1].id, fix="renumber"))
    for sh in s.sheets:
        if not sh.number and sh.placed:
            out.append(Issue(STOP, "no-number", "The layout '{}' has drawings and no sheet number.".format(sh.title), sh.id))
        nums = {}
        for p in sh.placed:
            if p.number:
                nums.setdefault(p.number, []).append(p)
        for n, ps in sorted(nums.items()):
            if len(ps) > 1:
                out.append(Issue(STOP, "drawing-number", "{} has {} drawings numbered {}.".format(sh.number, len(ps), n), sh.id,
                                 [p.detail for p in ps], "update"))
    return out


def _views(s):
    out = []
    waiting = set(i for _, ids in s.lost for i in ids)
    for name, ids in s.lost:
        out.append(Issue(STOP, "lost-sheet", "The sheet {} did not come back with Redo.".format(name), None, [], "pages"))
    on = {}
    for sh in s.sheets:
        for p in sh.placed:
            on.setdefault(p.drawing, []).append((sh, p))
    for v in s.views.values():
        at = on.get(v.id)
        where = " on {}".format(_names(sorted(set(sh.number for sh, _ in at)))) if at else ""
        first = at[0][0].id if at else None
        refs = [p.detail for _, p in at] if at else []
        if v.error:
            out.append(Issue(STOP, "failed", "{}{} could not be drawn: {}".format(v.title, where, v.error), first, refs))
        elif v.stale and at:
            out.append(Issue(STOP, "stale", "{}{} is out of date: {}.".format(v.title, where, v.stale), first, refs, "refresh"))
        if not at:
            if not v.table and v.id not in waiting:
                out.append(Issue(LOOK, "not-placed", "{} is not on any sheet.".format(v.title), None, [], None))
            continue
        for sh, p in at:
            if v.sheet_scale is None and p.scale is None:
                continue
            shown = p.scale or v.sheet_scale
            if shown and abs(shown / v.scale - 1.0) > 0.005:
                out.append(Issue(STOP, "scale", "{} on {} is shown at 1:{:g} and was drawn for 1:{:g}, so its texts and scale "
                                 "note are off.".format(v.title, sh.number, round(shown, 2), v.scale), sh.id, [p.detail]))
        if v.cut_off:
            out.append(Issue(LOOK, "cut-off", "{}{} is larger than its frame on the sheet.".format(v.title, where), first, refs))
    for sh in s.sheets:
        for p in sh.placed:
            if p.drawing and p.drawing not in s.views:
                out.append(Issue(STOP, "no-drawing", "A frame on {} belongs to a drawing that was deleted.".format(sh.number), sh.id,
                                 [p.detail]))
    return out


def _callouts(s):
    out = []
    title = lambda i: s.views[i].title if i in s.views else "a deleted drawing"
    lost = {}
    for c in s.callouts:
        if c.target not in s.views:
            out.append(Issue(STOP, "callout", "A callout on {} points to a drawing that was deleted.".format(title(c.on)), None,
                             [c.ref], "update"))
        elif c.should[1] == "-":
            lost.setdefault(c.target, []).append(c)
        elif tuple(c.says) != tuple(c.should):
            out.append(Issue(STOP, "callout", "A callout on {} says {}/{}; {} is {}/{}.".format(
                title(c.on), c.says[0], c.says[1], title(c.target), c.should[0], c.should[1]), None, [c.ref], "update"))
    waiting = set(i for _, ids in s.lost for i in ids)           # said once, for the sheet
    for t, cs in lost.items():
        if t in waiting:
            continue
        out.append(Issue(STOP, "callout", "{} is called out on {} and is not on any sheet.".format(
            title(t), _names(sorted(set(title(c.on) for c in cs)))), None, [c.ref for c in cs]))
    return out


def _marks(s):
    out = []
    by = {}
    for t in s.things:
        if t.mark:
            by.setdefault((t.name, t.mark), []).append(t)
    for (name, m), ts in sorted(by.items()):
        if len(ts) > 1 and (not ts[0].by_type or len(set(t.sig for t in ts)) > 1):
            what = "different {}s share the mark {}".format(name, m) if ts[0].by_type else "{}s share the number {}".format(name, m)
            out.append(Issue(STOP, "mark", "{} {}.".format(len(ts), what), None, [t.id for t in ts]))
    return out


def _tags(s):
    out = []
    missing, unseen = {}, {}
    for t in s.things:
        if not t.tag:
            continue
        if not t.seen_on:
            unseen.setdefault(t.name, []).append(t)
        elif not t.tagged_on:
            missing.setdefault(t.name, []).append(t)
        wrong = [x for x in t.said if x[0] != t.mark]
        if wrong:
            out.append(Issue(STOP, "tag", "The tag of {} {} says {}.".format(t.name, t.mark, wrong[0][0]), None, [wrong[0][1]], "update"))
    for name, ts in sorted(missing.items()):
        out.append(Issue(LOOK, "no-tag", "{} {} no tag on any plan.".format(
            _cap(name, len(ts)) + " " + _names(sorted(set(t.mark for t in ts))), "has" if len(ts) == 1 else "have"),
            None, [t.id for t in ts], "tags"))
    for name, ts in sorted(unseen.items()):
        out.append(Issue(LOOK, "unseen", "{} {} not on any plan of the set.".format(
            _cap(name, len(ts)) + " " + _names(sorted(set(t.mark or "?" for t in ts))), "is" if len(ts) == 1 else "are"),
            None, [t.id for t in ts]))
    for on, text, ref in s.orphans:
        out.append(Issue(STOP, "tag", "A tag {} on {} belongs to something that was deleted.".format(
            text, s.views[on].title if on in s.views else "a drawing"), None, [ref], "update"))
    return out


def _cap(name, n):
    w = name + ("s" if n != 1 and not name.endswith("s") else "")
    return w[:1].upper() + w[1:]


def _tables(s):
    out = []
    for title, diffs in s.tables:
        for r, c, model, typed in diffs:
            out.append(Issue(LOOK, "typed", "{}, {}: {} is typed as '{}', the model says '{}'.".format(
                title, r, c, typed, model)))
    for title, col, rows in s.blanks:
        out.append(Issue(LOOK, "blank", "{}: {} is empty for {}.".format(title, col, _names(rows))))
    return out


def overlaps(texts, slack=0.02):
    """Pairs of texts whose boxes overlap by more than `slack` inches in both directions."""
    out = []
    xs = sorted(texts, key=lambda t: t.box[0])
    for i, a in enumerate(xs):
        for b in xs[i + 1:]:
            if b.box[0] >= a.box[2] - slack:
                break
            if a.group is not None and a.group == b.group:
                continue
            if min(a.box[3], b.box[3]) - max(a.box[1], b.box[1]) > slack and min(a.box[2], b.box[2]) - b.box[0] > slack:
                out.append((a, b))
    return out


def _short(t):
    t = " ".join((t or "").split())
    return t if len(t) <= 24 else t[:22] + "..."


def _texts(s):
    out = []
    for sh in s.sheets:
        ts = [t for t in s.texts.get(sh.id, []) if t.text.strip()]
        for a, b in overlaps(ts):
            out.append(Issue(LOOK, "overlap", "On {}, '{}' and '{}' overlap.".format(sh.number or sh.title, _short(a.text), _short(b.text)),
                             sh.id, [r for r in (a.ref, b.ref) if r]))
        for t in ts:
            if t.box[0] < 0 or t.box[1] < 0 or t.box[2] > sh.w or t.box[3] > sh.h:
                out.append(Issue(LOOK, "off-sheet", "On {}, '{}' runs off the paper.".format(sh.number or sh.title, _short(t.text)), sh.id,
                                 [t.ref] if t.ref else []))
    return out


def _project(s):
    empty = [k for k, v in s.project.items() if not v]
    if not empty:
        return []
    return [Issue(LOOK, "title-block", "The title block has no {} yet (MCSheets, Project).".format(_names([k.lower() for k in empty])))]
