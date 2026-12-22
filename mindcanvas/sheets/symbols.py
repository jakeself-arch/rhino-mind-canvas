"""Callouts, tags, drawing titles and title blocks: what a drawing needs (`wants`), and bringing the symbols that
are there in line with it (`sync`).

A symbol is a normal block instance or curve. Its attribute user text holds what it says, and it remembers where
the tool put it (mc.dwg.at): moved by hand, it keeps its distance from what it belongs to; scaled or swapped for
another block, it stays that way; deleted, it stays away.
"""

import math

import Rhino

from .. import units
from . import glyphs, links, placing, store

G = Rhino.Geometry
D = Rhino.DocObjects
AT = "mc.dwg.at"
ITEM = "mc.dwg.item"                    # on a tag: the id of what it tags
DASHED = "Dashed"
FORMER = {"MC View Tag": ("MC Callout", "MC Elevation Tag"), "MC Section Arrow": ("MC Callout Pointer",),
          "MC Exterior Elevation Arrow": ("MC Callout Pointer", "MC Exterior Elevation"),
          "MC Interior Elevation Arrow": ("MC Callout Pointer", "MC Interior Elevation")}


# -- blocks --------------------------------------------------------------------------------------------------------
def block(doc, glyph):
    """The block of a glyph, made when the model has none of that name."""
    idef = doc.InstanceDefinitions.Find(glyph.name)
    if idef is not None and not idef.IsDeleted:
        return idef.Index
    from . import board
    geoms, attrs = [], []

    def add(g, layer_name, order):
        a = D.ObjectAttributes()
        a.LayerIndex = store.layer(doc, layer_name)
        a.DisplayOrder = order
        geoms.append(g)
        attrs.append(a)
    P = lambda q: [G.Point3d(x, y, 0) for x, y in q]
    for pts, color in glyph.fills:
        h = G.Hatch.Create(G.Plane.WorldXY, G.PolylineCurve(P(pts)), [], board.patterns.index(doc, "Solid"), 0.0, 1.0)
        if h is not None:
            add(h, "White fill" if color == "white" else "Black fill", -2)
    for pts, pen in glyph.lines:
        add(board.curve(P(pts)), pen, -1)
    for text, x, y, h, align, bold in glyph.texts:
        t = text if isinstance(text, str) else text.rhino()
        add(board.make_text(doc, t, (x, y), h, align, bold), "Titles" if "Title" in glyph.name else "Tags", 0)
    i = doc.InstanceDefinitions.Add(glyph.name, "Rhino Mind Canvas: " + glyph.about, G.Point3d.Origin, geoms, attrs)
    if i < 0:
        raise RuntimeError("Rhino could not make the block '{}'".format(glyph.name))
    return i


# -- what a drawing needs ----------------------------------------------------------------------------------------
class Want(object):
    """key       what it is, for good ("tag|<item>", "call|<drawing>|a")
    glyph     a Glyph, or None for a plain curve (pts, layer)
    values    {attribute key: text}
    anchor    the paper point it goes with; options: places for it, best first
    rot       degrees
    follow    key of the symbol it sits on, shift: at this distance from it
    box       the space it takes with what follows it, when that is more than the glyph's"""

    def __init__(self, key, glyph=None, values=None, anchor=(0.0, 0.0), options=None, rot=0.0, follow=None, pts=None, layer="Callouts",
                 dashed=False, item=None, shift=(0.0, 0.0), box=None):
        self.key, self.glyph, self.values, self.anchor, self.rot = key, glyph, dict(values or {}), anchor, rot
        self.options, self.follow, self.pts, self.layer, self.dashed, self.item = options or [anchor], follow, pts, layer, dashed, item
        self.shift, self.box = shift, box or (glyph.box if glyph is not None else None)


def carries(d, kind):
    """Does the drawing show tags of a kind? The set's own choice unless it was changed for this drawing."""
    if d.table:
        return False
    v = d.tags.get(kind.key)
    if v is not None:
        return bool(v)
    return d.kind in kind.tag_on


def calls(d):
    return d.tags.get("callouts", True) is not False


def visible(d, item, level):
    """Can this drawing show the item (for a tag)? level = the number of the plan's level."""
    if item.at is None:
        return False
    u, v, w = d.local(item.at)
    c = d.crop
    if not (c[0] <= u <= c[2] and c[1] <= v <= c[3]):
        return False
    if abs(d.z[2]) > 0.9:
        return level is not None and item.level == level
    if d.cut and w >= 0 or d.depth > 0 and w < -d.depth:
        return False
    face = sum(a * b for a, b in zip(item.n, d.z))
    return face > 0.9 if d.kind == "elevation" else abs(face) > 0.9


def level_number(d, levels):
    """The level of a plan (or of a detail of one)."""
    if not levels or abs(d.z[2]) < 0.9 or not d.cut:
        return None
    floor = d.origin[2] - (d.depth if d.depth > 0 else 0.0)
    return min(levels, key=lambda L: abs(L.z - floor)).number


def paper(d, p, k):
    """A model point on a drawing, inches on paper from its origin."""
    u, v, _ = d.local(p)
    return (u / k, v / k)


def tag_wants(d, kinds, items, levels, k):
    out = []
    n_level = level_number(d, levels)
    for key, kind in kinds.items():
        if not carries(d, kind):
            continue
        g = glyphs.tag_glyph(kind.shape)
        for it in items.get(key, ()):
            if not it.mark or not visible(d, it, n_level):
                continue
            p = paper(d, it.at, k)
            if abs(d.z[2]) > 0.9:
                n = (sum(a * b for a, b in zip(it.n, d.x)), sum(a * b for a, b in zip(it.n, d.y)))
                L = math.hypot(*n) or 1.0
                r = 0.5 * max(g.box[2] - g.box[0], g.box[3] - g.box[1])
                opts = placing.around(p, (n[0] / L, n[1] / L), it.clear / k, r)
                if kind.key == "door":                       # doors: inside first, where the leaf opens onto the room
                    opts = [opts[i] for i in (3, 0, 4, 5, 1, 2)] + opts[6:]
            else:
                p = (p[0], p[1] + 0.5 * it.high / k)
                opts = [p] + [(p[0], p[1] + dy) for dy in (0.25, -0.25, 0.5, -0.5)]
            out.append(Want("tag|{}|{}".format(key, it.id), g, {"Mark": it.mark}, p, opts, item="{}|{}".format(key, it.id)))
    return out


def _turn(d, t):
    """How far a pointer on drawing d has to turn to show the way drawing t looks."""
    z = tuple(-c for c in t.z)
    x, y = sum(a * b for a, b in zip(z, d.x)), sum(a * b for a, b in zip(z, d.y))
    return math.degrees(math.atan2(y, x)) - 90.0, (x, y)


def _bubble(key, t, where, at, options=None):
    n, s = links.callout(where, t.id)
    return [Want(key, glyphs.SYMBOLS["MC Callout"], {"Number": n, "Sheet": s}, at, options)]


def _view(key, t, where, at, options, rot, v):
    """The tag of a section or an elevation: number over sheet, and a triangle that points the way the drawing looks."""
    n, s = links.callout(where, t.id)
    text, arrow = glyphs.SYMBOLS["MC View Tag"], glyphs.SYMBOLS[glyphs.ARROWS[t.kind]]
    r = glyphs.view_reach(v)
    ps = [(v[0] * (r + y) + v[1] * x, v[1] * (r + y) - v[0] * x) for x, y in arrow.lines[0][0]]
    b = text.box
    box = (min([b[0]] + [p[0] for p in ps]), min([b[1]] + [p[1] for p in ps]), max([b[2]] + [p[0] for p in ps]), max([b[3]] + [p[1] for p in ps]))
    return [Want(key, text, {"Number": n, "Sheet": s}, at, options, box=box),
            Want(key + "|to", arrow, {}, at, rot=rot, follow=key, shift=(v[0] * r, v[1] * r))]


def callout_wants(d, book, where, levels, k, content):
    """Callouts on drawing d. content = (u0, v0, u1, v1) of the building on it, paper inches."""
    if d.table or not calls(d):
        return []
    out = []
    R = glyphs.R
    area = tuple(v / k for v in d.crop)
    plan = d.kind == "plan"
    n_level = level_number(d, levels) if plan else None
    lowest = min([abs(L.number) for L in levels or []] or [0])
    for e in sorted(book.entries.values(), key=lambda e: e.id):
        t = e.d
        if t.id == d.id or t.table:
            continue
        if t.kind == "detail" and t.source.get("of") == d.id:
            c = tuple(v / k for v in t.crop)
            out.append(Want("call|{}|box".format(t.id), pts=glyphs.rect(*c), anchor=(c[0], c[1]), dashed=True))
            g = R + 0.02
            q = 0.7071 * g
            opts = [(c[2] + q, c[3] + q), (c[0] - q, c[3] + q), (c[2] + q, c[1] - q), (c[0] - q, c[1] - q),
                    (c[2] + g, 0.5 * (c[1] + c[3])), (c[0] - g, 0.5 * (c[1] + c[3]))]
            out += _bubble("call|{}".format(t.id), t, where, (c[0], c[1]), opts)
            continue
        if not plan:
            continue
        rot, v = _turn(d, t)
        if t.kind in ("section", "interior") and t.source.get("type") in ("line", "clip"):
            ends = _reach(e, t)
            a, b = paper(d, t.world(ends[0], 0.0), k), paper(d, t.world(ends[1], 0.0), k)
            if t.kind == "section":
                for tag, p, q in (("a", a, b), ("b", b, a)):
                    p = placing.clamp(p, area, 0.4)
                    L = math.hypot(q[0] - p[0], q[1] - p[1])
                    if L < 0.8:
                        continue
                    s = ((q[0] - p[0]) / L, (q[1] - p[1]) / L)
                    key = "call|{}|{}".format(t.id, tag)
                    r, h = glyphs.view_reach(v), 0.5 * glyphs.VIEW_W          # the triangle stands on the cut line
                    at = (p[0] - v[0] * r, p[1] - v[1] * r)
                    out += _view(key, t, where, at, None, rot, v)
                    out.append(Want(key + "|line", pts=[(p[0] - s[0] * h, p[1] - s[1] * h), (p[0] + s[0] * (h + 0.45), p[1] + s[1] * (h + 0.45))],
                                    anchor=at, follow=key))
            elif _on_level(t, n_level, levels):
                g = glyphs.view_reach(v) + glyphs.VIEW_H           # the tip touches the line
                m = (0.5 * (a[0] + b[0]) - v[0] * g, 0.5 * (a[1] + b[1]) - v[1] * g)
                along = [(m[0] + (b[0] - a[0]) * f, m[1] + (b[1] - a[1]) * f) for f in (0.0, 0.2, -0.2, 0.35, -0.35)]
                out += _view("call|{}|a".format(t.id), t, where, m, along, rot, v)
        elif t.kind == "elevation" and n_level is not None and abs(n_level) == lowest and content is not None:
            x0, y0, x1, y1 = content
            g = glyphs.view_reach(v) + glyphs.VIEW_H + 0.1
            side = {(0, 1): ((x0, y0 - g), (x1, y0 - g)), (0, -1): ((x0, y1 + g), (x1, y1 + g)), (1, 0): ((x0 - g, y0), (x0 - g, y1)),
                    (-1, 0): ((x1 + g, y0), (x1 + g, y1))}.get((int(round(v[0])), int(round(v[1]))))
            if side is not None:
                opts = placing.between(*side)
                out += _view("call|{}|a".format(t.id), t, where, opts[0], opts, rot, v)
    return out


def _reach(e, t):
    """The ends of a section's line along its x."""
    c = e.cutline
    if c is not None and isinstance(c.Geometry, G.Curve):
        a, b = c.Geometry.PointAtStart, c.Geometry.PointAtEnd
        us = sorted((t.local((a.X, a.Y, a.Z))[0], t.local((b.X, b.Y, b.Z))[0]))
        return us[0], us[1]
    return t.crop[0], t.crop[2]


def _on_level(t, n_level, levels):
    if not levels:
        return True
    return min(levels, key=lambda L: (L.z > t.origin[2] + 1e-6, abs(L.z - t.origin[2]))).number == n_level


# -- bringing them in line -----------------------------------------------------------------------------------------
class Space(object):
    """Where the symbols of a drawing or a sheet live: k = model or page units for an inch on paper, (x, y, z) =
    the point that paper (0, 0) lies on, view = the layout (None: model space)."""

    def __init__(self, doc, k, origin, owner, part, view=None):
        self.doc, self.k, self.o, self.owner, self.part, self.view = doc, k, origin, owner, part, view

    def point(self, p):
        return G.Point3d(self.o[0] + p[0] * self.k, self.o[1] + p[1] * self.k, self.o[2])

    def paper(self, q):
        return ((q.X - self.o[0]) / self.k, (q.Y - self.o[1]) / self.k)

    def attributes(self, layer_name, key):
        a = store.attributes(self.doc, layer_name, self.owner, self.part, key)
        return store.on_page(a, self.view) if self.view is not None else a


def _memo(p, anchor, rot, k):
    return ",".join("{:.5f}".format(v + 0.0) for v in (p[0], p[1], anchor[0], anchor[1], rot, k))


def _read_memo(obj):
    raw = store.text(obj, AT)
    try:
        v = [float(x) for x in raw.split(",")]
        return ((v[0], v[1]), (v[2], v[3]), v[4], v[5])
    except (AttributeError, ValueError, IndexError):
        return None


def _here(obj, sp):
    if isinstance(obj, D.InstanceObject):
        return sp.paper(obj.InsertionPoint)
    return sp.paper(obj.Geometry.PointAtStart)


def _layer_of(w):
    if w.glyph is None:
        return w.layer
    return "Tags" if w.key.startswith("tag|") else ("Titles" if w.key.startswith("title") else "Callouts")


def sync(sp, txn, wants, objs, known, lines=None, area=(-1e9, -1e9, 1e9, 1e9), restore=False, group=None):
    """objs: the symbols that are there. known: keys placed before (missing ones were deleted by hand).
    lines: the linework under them (placing.Lines), None when it didn't change. Returns (keys now known, number of
    changes)."""
    doc = sp.doc
    settled = lines is None                 # nothing drawn anew: what has a place keeps it
    lines = lines or placing.Lines()
    have, extra = {}, []
    for o in objs:
        key = store.text(o, store.KEY)
        if key in have:
            extra.append(o)              # a copy: his own, but it can't say the right thing for long
        else:
            have[key] = o
    was_there = set(have)
    known = set(known or ())
    want = dict((w.key, w) for w in wants)
    n = 0
    for key in [x for x in have if x not in want]:
        txn.delete(have.pop(key))
        n += 1
    for o in extra:
        txn.delete(o)
        n += 1
    off = set(x for x in known if x in want and x not in have) if not restore else set()
    # a pointer or a stub goes with its callout
    off |= set(w.key for w in wants if w.follow in off)
    pos, taken = {}, []
    memo = dict((x, _read_memo(o)) for x, o in have.items())
    by_hand = {}
    for w in wants:                                    # those moved by hand keep their distance
        o, m = have.get(w.key), memo.get(w.key)
        if o is None or w.key in off:
            continue
        p = _here(o, sp)
        if m is not None and abs(m[3] - sp.k) > 1e-9 * sp.k:                # another scale: paper units changed
            p = _rescale(o, sp, m[3])
        if m is None or math.hypot(p[0] - m[0][0], p[1] - m[0][1]) > 0.01:
            a0 = m[1] if m else w.anchor
            by_hand[w.key] = pos[w.key] = (p[0] + w.anchor[0] - a0[0], p[1] + w.anchor[1] - a0[1])
            if w.glyph is not None and w.follow is None:
                taken.append(placing.shift(w.box, pos[w.key]))
    todo = [w for w in wants if w.key not in off and w.key not in pos and w.glyph is not None and w.follow is None]
    for w in sorted(todo, key=lambda w: (len(w.options), w.key)):            # the ones without a choice first
        m = memo.get(w.key)
        last = None if m is None else (m[0][0] + w.anchor[0] - m[1][0], m[0][1] + w.anchor[1] - m[1][1])
        opts = w.options
        if settled and last is not None:
            pos[w.key] = last
        else:
            pos[w.key] = placing.choose(opts, w.box, lines, taken, area, last) if len(opts) > 1 else opts[0]
        taken.append(placing.shift(w.box, pos[w.key]))
    for w in wants:
        if w.key in off:
            continue
        o = have.get(w.key)
        if w.glyph is None:
            n += _curve(sp, txn, w, o, pos, by_hand, group)
            continue
        if w.key not in pos:
            f = pos.get(w.follow, w.options[0])
            pos[w.key] = (f[0] + w.shift[0], f[1] + w.shift[1])
        p = pos[w.key]
        rot = w.rot
        if o is not None and o.InstanceDefinition.Name in FORMER.get(w.glyph.name, ()):       # the tag had another look before
            txn.delete(o)
            o = None
        if o is None:
            x = G.Transform.Translation(G.Vector3d(sp.point(p))) * G.Transform.Rotation(math.radians(rot), G.Vector3d.ZAxis, G.Point3d.Origin) \
                * G.Transform.Scale(G.Point3d.Origin, sp.k)
            a = sp.attributes(_layer_of(w), w.key)
            a.SetUserString(AT, _memo(p, w.anchor, rot, sp.k))
            if w.item:
                a.SetUserString(ITEM, w.item)
            for kk, v in w.values.items():
                a.SetUserString(kk, v or " ")
            if group is not None:
                a.AddToGroup(group)
            txn.add_block(block(doc, w.glyph), x, a)
            n += 1
            continue
        m = memo[w.key]
        turn, grow = (rot - m[2], sp.k / m[3]) if m else (0.0, 1.0)
        q, to = o.InsertionPoint, sp.point(p)
        changed = False
        if q.DistanceTo(to) > 1e-4 * sp.k or abs(turn) > 1e-3 or abs(grow - 1.0) > 1e-9:
            x = G.Transform.Translation(to - q)
            if abs(turn) > 1e-3:
                x = x * G.Transform.Rotation(math.radians(turn), G.Vector3d.ZAxis, q)
            if abs(grow - 1.0) > 1e-9:
                x = x * G.Transform.Scale(q, grow)
            txn.move(o, x)
            o = doc.Objects.FindId(o.Id)
            changed = True
        a = o.Attributes.Duplicate()
        new = dict(w.values)
        # where the tool would have put it: only the anchor moves on for one that was moved by hand
        auto = p if w.key not in by_hand or m is None else (m[0][0] + w.anchor[0] - m[1][0], m[0][1] + w.anchor[1] - m[1][1])
        new[AT] = _memo(auto, w.anchor, rot, sp.k)
        if w.item:
            new[ITEM] = w.item
        diff = dict((kk, v or " ") for kk, v in new.items() if (a.GetUserString(kk) or " ") != (v or " "))
        if diff:
            for kk, v in diff.items():
                a.SetUserString(kk, v)
            txn.modify(o, a)
            changed = True
        n += 1 if changed else 0
    # what he deleted stays known also while the drawing doesn't need it
    return sorted(set(want) | (set() if restore else set(x for x in known if x not in want and x not in was_there))), n


def _rescale(o, sp, k0):
    """Paper position in the scale the symbol was placed for."""
    q = o.InsertionPoint if isinstance(o, D.InstanceObject) else o.Geometry.PointAtStart
    return ((q.X - sp.o[0]) / k0, (q.Y - sp.o[1]) / k0)


def _curve(sp, txn, w, o, pos, by_hand, group):
    from . import board
    pts = w.pts
    f = pos.get(w.follow)
    if w.follow is not None and f is not None:
        dx, dy = f[0] - w.anchor[0], f[1] - w.anchor[1]
        pts = [(x + dx, y + dy) for x, y in pts]
    sig = ";".join("{:.4f},{:.4f}".format(x + 0.0, y + 0.0) for x, y in pts) + "@{:.6g}".format(sp.k)
    geom = board.curve([sp.point(p) for p in pts])
    if o is None:
        a = sp.attributes(w.layer, w.key)
        a.SetUserString(AT, sig)
        if w.dashed:
            i = store.linetype(sp.doc, DASHED)
            if i >= 0:
                a.LinetypeSource, a.LinetypeIndex = D.ObjectLinetypeSource.LinetypeFromObject, i
        if group is not None:
            a.AddToGroup(group)
        txn.add(geom, a)
        return 1
    was = store.text(o, AT)
    if was == sig:
        return 0
    now = [sp.paper(q) for q in board._points(o.Geometry) or []]
    old = [tuple(float(v) for v in q.split(",")) for q in was.split("@")[0].split(";")] if was else []
    if len(now) != len(old) or any(math.hypot(a[0] - b[0], a[1] - b[1]) > 0.02 for a, b in zip(now, old)):
        if was and was.endswith("@{:.6g}".format(sp.k)):
            return 0                     # he reshaped it: it is his
    txn.replace(o, geom)
    o = sp.doc.Objects.FindId(o.Id)
    a = o.Attributes.Duplicate()
    a.SetUserString(AT, sig)
    txn.modify(o, a)
    return 1


def says(obj):
    """What a symbol shows: {key: text} of its attributes."""
    a = obj.Attributes
    return dict((k, a.GetUserString(k)) for k in ("Number", "Sheet", "Mark", "Title", "Scale") if a.GetUserString(k))


def board_space(doc, e):
    return Space(doc, e.d.scale * units.inch_scale(doc), e.d.board, e.id, store.SYMBOL)


def refresh_texts(doc, txn, obj, values):
    """Only what a symbol says. Returns True when it changed."""
    diff = dict((k, v or " ") for k, v in values.items() if (obj.Attributes.GetUserString(k) or " ") != (v or " "))
    if not diff:
        return False
    a = obj.Attributes.Duplicate()
    for k, v in diff.items():
        a.SetUserString(k, v)
    txn.modify(obj, a)
    return True
