"""Drawing sets without Rhino: numbering, callouts, tags, schedules, change detection, hand edits, rolling back and
the check before printing, on a stand-in document (sheet_doc.py) with a small house (sheet_house.py).

    python3 tests/offline/test_sheets.py [name ...]
"""

import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sheet_doc as sd  # noqa: E402
import sheet_house as sh  # noqa: E402
from mindcanvas import meta, units  # noqa: E402
from mindcanvas.sheets import (board, check, diff, edit, glyphs, kinds, layouts, levels, links, marks, numbering, placing, refresh,  # noqa: E402
                               setup, snapshot, store, symbols, tables, views, watch)
from mindcanvas.sheets.model import Drawing  # noqa: E402


def near(a, b, e=1e-6):
    assert len(a) == len(b) and all(abs(x - y) < e for x, y in zip(a, b)), (a, b)


def made(**k):
    sys.modules["scriptcontext"].sticky.clear()
    H = sh.cottage()
    H.made = setup.make(H.doc, **k)
    assert not H.made.report.failed, [(e.d.title, m) for e, m in H.made.report.failed]
    assert not H.made.notes, H.made.notes
    return H


def book(H):
    return store.read(H.doc)


def by_title(H, title):
    return next(e for e in book(H).entries.values() if e.d.title == title)


def page(H, number):
    return next(p for p in book(H).pages if p.sheet.number == number)


def symbol(e, start):
    return next(o for o in e.symbols if store.text(o, store.KEY).startswith(start))


def says(o):
    return tuple(o.Attributes.GetUserString(k) for k in ("Number", "Sheet"))


def issues(H, code=None):
    xs = check.run(snapshot.take(H.doc))
    return [x for x in xs if code is None or x.code == code]


def cell(H, title, row, col):
    e = by_title(H, title)
    r = next(k for k, o in e.cells.items() if k.endswith("|mark") and board.plain(o).strip() == row).rsplit("|", 1)[0]
    return e, "{}|{}".format(r, col)


# -- numbers, paper, scales ------------------------------------------------------------------------------------------------
def test_numbers():
    assert numbering.split_name("A-101 First floor plan") == ("A-101", "First floor plan")
    assert numbering.split_name("A1.1 - Plans") == ("A1.1", "Plans")
    assert numbering.split_name("Page 1") == ("", "Page 1")
    assert numbering.next_number(1, ["A-101", "A-103", "A-201"]) == "A-104"
    assert numbering.next_number(3, ["A1.1"], style="A1.1") == "A3.1"
    assert numbering.renumber(["A-102", "A-101", "S-1", "A-205"]) == ["A-101", "A-102", "S-1", "A-201"]
    assert numbering.renumber(["A-101", "A-201"], "A1.1") == ["A1.1", "A2.1"]
    assert sorted(["A-201", "A-102", "A-1010", "A-101"], key=numbering.sort_key)[:3] == ["A-101", "A-102", "A-201"]


def test_scales():
    for name, r in numbering.SCALES:
        assert numbering.parse_scale(numbering.scale_label(r)) == r, name
    assert numbering.parse_scale("1/4") == 48 and numbering.parse_scale("1:50") == 50 and numbering.scale_label(50) == "1:50"
    try:
        numbering.parse_scale("a bit smaller")
        assert False
    except ValueError as ex:
        assert "1:50" in str(ex)


def test_packing():
    a = numbering.Frame(36, 24).area
    items = [(i, 14.0, 5.0) for i in range(5)]
    spots = numbering.pack(items, a)
    assert [s.page for s in spots] == [0, 0, 0, 0, 0] and len(spots) == 5
    for s in spots:
        assert s.x >= a[0] - 1e-6 and s.x + s.w <= a[2] + 1e-6 and s.y - numbering.TITLE_H >= a[1] - 1e-6 and s.y + s.h <= a[3] + 1e-6
    for i, s in enumerate(spots):
        for t in spots[i + 1:]:
            assert placing.overlap((s.x, s.y, s.x + s.w, s.y + s.h), (t.x, t.y, t.x + t.w, t.y + t.h)) == 0
    assert max(s.page for s in numbering.pack([(i, 20, 12) for i in range(3)], a)) == 2
    taken = []
    for n in range(8):
        at = numbering.free_spot(9, 6, a, taken)
        if at is None:
            break
        r = (at[0], at[1] - numbering.TITLE_H, at[0] + 9, at[1] + 6)
        assert all(placing.overlap(r, t) == 0 for t in taken)
        taken.append(r)
    assert len(taken) == 8


def test_unit_guess():
    assert numbering.unit_guess(36, 36) == 1 and numbering.unit_guess(3, 36) == 12 and numbering.unit_guess(914.4, 36) == 1 / 25.4
    assert numbering.unit_guess(17, 36) is None


# -- marks ---------------------------------------------------------------------------------------------------------------------
def test_marks():
    T = marks.Thing
    got, _ = marks.assign([T("a", "x", 0, order=(2,)), T("b", "x", 0, order=(1,)), T("c", "x", 1), T("d", "x", -1)], "level")
    assert got == {"b": "101", "a": "102", "c": "201", "d": "001"}
    got, _ = marks.assign([T("a", "x", 0, "101"), T("b", "x", 0, "101"), T("c", "x", 0, "102", True)], "level")
    assert got == {"a": "101", "b": "103", "c": "102"}                    # a copy gets its own number, a typed one stays
    got, table = marks.assign([T("a", "x"), T("b", "y"), T("c", "x")], "letter")
    assert got == {"a": "A", "b": "B", "c": "A"}
    got, table = marks.assign([T("a", "z", 0, "A"), T("b", "y", 0, "B"), T("c", "x", 0, "A")], "letter", table)
    assert got == {"a": "C", "b": "B", "c": "A"}                          # one window of type A became another type
    got, _ = marks.assign([T("a", "z", 0, "A"), T("c", "z", 0, "A")], "letter", {"A": "x"})
    assert got == {"a": "A", "c": "A"}                                    # the whole type changed: it keeps its letter
    assert "I" not in marks.LETTERS and "O" not in marks.LETTERS and marks.letter(24) == "AA"


# -- schedules -------------------------------------------------------------------------------------------------------------------
def test_tables():
    C = tables.Column

    class It(object):
        def __init__(self, id, mark, **c):
            self.id, self.mark, self.cells = id, mark, c
    cols = [C("mark", "Mark", 0.6), C("qty", "Qty", 0.5), C("size", "Size", 1.0), C("note", "Remarks", 1.0, hand=True)]
    t = tables.build("w", "Windows", cols, [It("1", "B", size="3 x 4"), It("2", "A", size="2 x 2"), It("3", "B", size="3 x 5")], True)
    assert [r.id for r in t.rows] == ["A", "B"] and t.rows[1].cells["qty"] == "2" and t.rows[1].cells["size"] == "3 x 4 / 3 x 5"
    lay = tables.lay_out(t)
    baked = dict((c.id, c.text) for c in lay.cells if c.id)
    typed = tables.typed_over(baked, dict(baked, **{"A|note": "egress", "B|size": "3 x 5"}), {})
    assert typed == {"A": {"note": "egress"}, "B": {"size": "3 x 5"}}
    assert [(r.id, c.key, m, x) for r, c, m, x in tables.differences(t, typed)] == [("B", "size", "3 x 4 / 3 x 5", "3 x 5")]
    assert tables.tidy(t, {"A": {"size": "2 x 2"}}) == {}
    long = tables.build("w", "Windows", cols, [It(str(i), marks.letter(i)) for i in range(60)], True)
    lay = tables.lay_out(long, max_h=10.0)
    assert lay.h <= 10.0 and lay.w > 6.0 and len([c for c in lay.cells if c.id and c.id.endswith("|mark")]) == 60


# -- linework ---------------------------------------------------------------------------------------------------------------------
def L(*pts, **k):
    return diff.Item(diff.LINE, k.get("layer", "Edges"), list(pts))


def test_diff():
    a, b, c = L((0, 0), (1, 0)), L((0, 1), (1, 1)), L((0, 2), (1, 2))
    assert L((1, 0), (0, 0)).key == a.key and L((0, 0), (1, 0.0001)).key == a.key and L((0, 0), (1, 0.01)).key != a.key
    T = diff.There
    p = diff.compare([a, b, c], [T(1, a.key), T(2, b.key)], [a.key, b.key])
    assert p.keep == 2 and [i.key for i, _ in p.add] == [c.key] and not p.delete
    p = diff.compare([a, c], [T(1, a.key)], [a.key, c.key])
    assert not p.add and p.removed == set([c.key])                              # he deleted c: it stays away
    p = diff.compare([a], [T(1, a.key), T(2, b.key, now="else")], [a.key, b.key])
    assert len(p.release) == 1 and not p.delete                                  # he reshaped b: it is his
    moved = L((0, 1.2), (1, 1.2))
    p = diff.compare([a, moved], [T(1, a.key), T(2, b.key, look={"pen": 1}, pts=b.pts, layer="Edges")], [a.key, b.key])
    assert p.add == [(moved, {"pen": 1})] and len(p.delete) == 1                 # his pen goes on to the line that replaces it


def test_clip():
    box = (0, 0, 10, 10)
    assert diff.clip_line([(-5, 5), (15, 5)], box) == [[(0.0, 5.0), (10.0, 5.0)]]
    assert len(diff.clip_line([(-1, 1), (5, 1), (5, 20), (6, 20), (6, 1)], box)) == 2
    assert diff.clip_line([(20, 20), (30, 30)], box) == []
    near([v for p in diff.clip_loop([(-5, -5), (5, -5), (5, 5), (-5, 5)], box)[:4] for v in sorted(p)], [v for p in ((5, 0), (5, 5), (0, 5), (0, 0)) for v in sorted(p)])


def test_engine_drawing():
    """A drawing of the MCDrawing engine becomes lines on the right layers, measured from the drawing's origin."""
    class R(object):
        def __init__(s, loops, fill="white", hatch=()):
            s.loops, s.spec, s.hatch, s.ground, s.small = loops, {"fill": fill}, list(hatch), False, False

    class Dwg(object):
        anchor, depths = (100.0, 50.0), (0.0, 1000.0, 10.0)
        lines = [([(100, 50), (125.4, 50)], "edge", 0.0), ([(100, 60), (110, 60)], "silhouette", 0.9), ([(0, 0), (1000, 0)], "tone", 0.0)]
        ground, outlines, cut_lines = [], [[(100, 50), (125.4, 50), (125.4, 75.4), (100, 75.4), (100, 50)]], []

        def painter_regions(s):
            return [R([[(100, 50), (125.4, 50), (125.4, 75.4), (100, 75.4), (100, 50)]])]
    d = Drawing(kind="section", scale=48, crop=(0, 0, 200, 200))
    xs = views.items(Dwg(), d, 1.0)
    assert [x.layer for x in xs] == ["Edges", "Beyond", "White fill", "Cut layers", "Cut"], xs
    near([v for p in xs[0].pts for v in p], [0, 0, 1, 0])
    near([v for p in xs[-1].pts for v in p], [0, 0, 1, 0, 1, 1, 0, 1, 0, 0])


def test_styles():
    for r in (192, 96, 64, 48, 32, 24, 16, 12, 8, 4, 50):
        st = views.style(r)
        assert st.scale == r and not st.tone.get("on") and not st.stipple.get("on") and not st.get("junction").get("on")
    from mindcanvas.drawing import styles
    assert not any(n.startswith("Sheet") for n in styles.names())                # MCDrawing's list stays as it was


def test_frames():
    for k in levels.SIDES:
        d = levels.side(k)
        z = d.z
        assert z == {"N": (0, 1, 0), "S": (0, -1, 0), "E": (1, 0, 0), "W": (-1, 0, 0)}[k], (k, z)
    d = Drawing(kind="section", source={"type": "line"})
    reach = levels.set_line(d, (0, 0, 0), (10, 0, 0), 0.0)
    assert reach == (0, 10) and d.z == (0, -1, 0)                                # it looks to the left: north
    levels.set_line(d, (-4, 2, 0), (12, 2, 0))
    assert d.origin == (0.0, 2.0, 0.0)                                           # longer line: the drawing doesn't jump
    c = Drawing(kind="section", source={"type": "clip"})
    levels.from_clip(c, (5, 5, 5), (0, 1, 0))
    assert c.z == (0, -1, 0) and c.x == (1, 0, 0)
    g = levels.group_levels([(0, 100), (0.5, 10), (10, 80), (-9, 60)], 2.5)
    assert [(x.name, x.z) for x in g] == [("Basement", -9), ("First floor", 0), ("Second floor", 10)]
    n = levels.with_names(g, [("Level 1", 0.0), ("Level 2", 10.14)], 2.5)
    assert [(x.name, x.number) for x in n] == [("Basement", -1), ("Level 1", 0), ("Level 2", 1)]


def test_links():
    P, S = links.Placed, links.Sheet
    a = S("s1", "A-201", "", 1, placed=[P("d1", "x", (0, 10, 5, 15)), P("d2", "y", (6, 10, 11, 15)), P("d3", "z", (0, 0, 5, 5), 2)])
    assert links.number_drawings(a) == {"d3": 2, "d1": 1, "d2": 3}
    w = links.places([a])
    assert links.callout(w, "x") == ("1", "A-201") and links.callout(w, "gone") == ("-", "-")
    a.number = "A-202"
    assert links.callout(links.places([a]), "x") == ("1", "A-202")


# -- the whole set -------------------------------------------------------------------------------------------------------------------
def test_make_set():
    H = made()
    b = book(H)
    assert [(p.sheet.number, p.sheet.title) for p in b.pages] == [
        ("A-001", "Cover sheet"), ("A-101", "First floor plan"), ("A-102", "Roof plan"), ("A-201", "Exterior elevations"),
        ("A-301", "Building sections"), ("A-601", "Schedules")]
    for p in b.pages:
        for pl in p.sheet.placed:                 # every detail shows its drawing's middle at its scale, locked
            o, d = p.details[pl.detail], b.entries[pl.drawing].d
            off, size = layouts.off_by(H.doc, o, d)
            assert off < 1e-6 and size < 1e-9 and o.Geometry.IsProjectionLocked and abs(pl.scale - d.scale) < 1e-6
    plan = by_title(H, "First floor plan")
    assert says(symbol(plan, "call|{}|a".format(by_title(H, "Section A").id))) == ("1", "A-301")
    assert len([o for o in plan.symbols if store.text(o, store.KEY).startswith("tag|door")]) == 5
    assert len([o for o in plan.symbols if store.text(o, store.KEY).startswith("tag|window")]) == 10
    # boards never overlap, and lie beside the model
    bs = [e.d.board_crop() for e in b.entries.values()]
    assert all(placing.overlap(x, y) == 0 for i, x in enumerate(bs) for y in bs[i + 1:]) and min(x[0] for x in bs) > 100
    assert [x.code for x in issues(H) if x.level == check.STOP] == []


def test_units():
    """The same house in inches, feet and millimetres gives the same sheets."""
    got = []
    for u in ("ft", "in", "mm"):
        sys.modules["scriptcontext"].sticky.clear()
        H = sh.cottage(sd.Doc(u, "in"))
        if u != "ft":
            f = {"in": 12.0, "mm": 304.8}[u]
            for o in H.doc.Objects.live():
                o.Geometry.Transform(sd.Transform.Scale(sd.Point3d.Origin, f))
        setup.make(H.doc, parts=("plans", "elevations", "sections"))
        got.append([(p.sheet.number, round(pl.scale, 4), tuple(round(v, 3) for v in pl.rect)) for p in book(H).pages for pl in p.sheet.placed])
    assert got[0] == got[1] == got[2], got


def test_again_adds_nothing():
    H = made()
    n = len(H.doc.Objects.live())
    m = setup.make(H.doc)
    assert not m.drawings and not m.pages and not m.report.drawn and m.report.texts == 0 and len(H.doc.Objects.live()) == n
    H.doc.Views.pages[-1].Close()                       # he deletes the schedules sheet: the schedules stay out of the set
    m = setup.make(H.doc)
    assert not m.pages


def test_only_changed_drawings():
    H = made()
    r = refresh.run(H.doc)
    assert not r.drawn and r.lines == 0 and r.texts == 0
    inner = H.box(33, 14, 0, 35, 16, 2.0, role="cabinet")            # a bed in the back room
    why = refresh.state_of(H.doc)
    t = dict((e.d.title, why[e.id]) for e in book(H).entries.values() if e.id in why)
    assert t["First floor plan"] == "the model changed" and t["Section A"] == "the model changed" and t["Section B"] is None, t
    r = refresh.run(H.doc)
    assert "Section B" not in [e.d.title for e in r.drawn] and "First floor plan" in [e.d.title for e in r.drawn]
    assert r.lines < 60, r.lines                                                     # only the lines that differ
    H.doc.Objects.Delete(inner)
    refresh.run(H.doc)
    assert not refresh.run(H.doc).drawn


def test_same_rebuild_is_no_change():
    """A wall that is rebuilt with the same result makes nothing out of date."""
    H = made()
    for o in H.doc.Objects.live():
        if isinstance(o.Geometry, sd.Brep):
            g, a = o.Geometry.Duplicate(), o.Attributes
            H.doc.Objects.Delete(o)
            H.doc.Objects.Add(g, a)
    assert not any(refresh.state_of(H.doc).values())


def test_hand_edits_survive():
    H = made()
    e = by_title(H, "South elevation")
    lines = [o for o in e.lines if isinstance(o.Geometry, sd.LineCurve)]
    a, b, c = lines[0], lines[5], lines[9]
    at = a.Attributes.Duplicate()
    at.PlotWeightSource, at.PlotWeight = "PlotWeightFromObject", 0.7
    H.doc.Objects.ModifyAttributes(a.Id, at)
    H.doc.Objects.Delete(b)
    H.doc.Objects.Transform(c.Id, sd.Transform.Translation(0, 0.4, 0), True)
    x0, y0, x1, y1 = e.d.board_crop()
    note = H.doc.Objects.Add(sd.Dimension((x0 + 1, y0 + 1, x0 + 3, y0 + 1.5), "12'-0\""), sd.Attributes())
    n = len(e.lines)
    H.box(20, -2.9, 0, 21, -2.4, 3, role="cabinet")                      # a planter on the porch
    refresh.run(H.doc)
    e = by_title(H, "South elevation")
    assert H.doc.Objects.FindId(a.Id).Attributes.PlotWeight == 0.7
    assert len(e.lines) >= n, (len(e.lines), n)
    key = store.text(b, store.KEY)
    assert not any(store.text(o, store.KEY) == key for o in e.lines)       # deleted by hand: stays away
    near([H.doc.Objects.FindId(c.Id).Geometry.P[0].Y], [c.Geometry.P[0].Y + 0.4])     # moved by hand: stays there
    assert H.doc.Objects.FindId(note) is not None


def test_moved_tag_keeps_its_place():
    H = made()
    plan = by_title(H, "First floor plan")
    door = next(o for o in H.doc.Objects.live() if (meta.get(o, meta.ASSEMBLY) or "").startswith("Door"))
    tag = symbol(plan, "tag|door|{}".format(door.Id))
    H.doc.Objects.Transform(tag.Id, sd.Transform.Translation(3, 1, 0), True)
    p = H.doc.Objects.FindId(tag.Id).InsertionPoint
    refresh.run(H.doc, force=True)
    q = H.doc.Objects.FindId(tag.Id).InsertionPoint
    near((p.X, p.Y), (q.X, q.Y))
    H.move(door.Id, 2, 0)                                              # the door moves: its tag goes along, as far off as before
    refresh.run(H.doc)
    r = H.doc.Objects.FindId(tag.Id).InsertionPoint
    near((r.X, r.Y), (p.X + 2, p.Y), 1e-3)
    H.doc.Objects.Delete(tag.Id)
    refresh.run(H.doc, force=True)
    assert not any("tag|door|{}".format(door.Id) in store.text(o, store.KEY) for o in by_title(H, "First floor plan").symbols)
    got = issues(H, "no-tag")
    assert len(got) == 1 and "Door 101" in got[0].message, got
    edit.fix(H.doc, got[0])
    assert not issues(H, "no-tag")


def test_renumber_keeps_callouts():
    H = made()
    v = page(H, "A-301").view
    v.PageName = "A-305 Building sections"
    refresh.relink(H.doc)
    plan = by_title(H, "First floor plan")
    assert says(symbol(plan, "call|{}|a".format(by_title(H, "Section B").id))) == ("2", "A-305")
    block = next(o for o in page(H, "A-305").symbols if store.text(o, store.PART) == store.BLOCK)
    assert block.Attributes.GetUserString("Sheet number") == "A-305"
    index = by_title(H, "Sheet index")
    assert "A-305" in [board.plain(o) for o in index.cells.values()]
    v.PageNumber = 1                                                       # its tab goes before the plans
    got = edit.renumber(H.doc)
    assert got == [("A-305", "A-301", "Building sections")], got
    got = edit.renumber(H.doc, style="A1.1")
    assert ("A-301", "A3.1", "Building sections") in got
    plan = by_title(H, "First floor plan")
    assert says(symbol(plan, "call|{}|b".format(by_title(H, "Section B").id))) == ("2", "A3.1")
    assert refresh.relink(H.doc) == 0 and [x.code for x in issues(H) if x.level == check.STOP] == []


def test_undo_of_names_and_pages():
    H = made()
    assert [n for n, _ in H.doc.undo_events] == ["Mind Canvas sheets"]

    class E(object):
        Document, CreatedByRedo = H.doc, False
    v = page(H, "A-201").view
    v.PageName = "A-207 Elevations"
    edit.renumber(H.doc)
    assert v.PageName == "A-201 Elevations"
    H.doc.undo_events[-1][1](None, E)
    assert v.PageName == "A-207 Elevations"


def test_view_tags():
    """Triangles: solid black for sections and exterior elevations, black lines for interior ones; the words level; tags of the first look are redrawn in place."""
    import math
    H = made()
    x = Drawing(kind="interior", title="Kitchen", depth=11.0, source={"type": "line", "v": [0.0, 9.0]})
    x.ends = ((2, 5, 0), (10, 9, 0))                                   # not square to the house
    setup.add(H.doc, x)
    plan = lambda: next(e for e in book(H).entries.values() if e.d.kind == "plan")
    b, e = book(H), plan()
    k = e.d.scale * units.inch_scale(H.doc)
    kinds_ = dict((i, y.d.kind) for i, y in b.entries.items())
    n = dict.fromkeys(("interior", "elevation", "section"), 0)
    for o in e.symbols:
        key = store.text(o, store.KEY).split("|")
        kind = kinds_.get(key[1])
        if key[0] != "call" or kind not in n or key[-1] != "to":
            continue
        n[kind] += 1
        inside = kind == "interior"
        assert o.InstanceDefinition.Name == glyphs.ARROWS[kind]
        g = glyphs.SYMBOLS[o.InstanceDefinition.Name]
        assert [c for _, c in g.fills] == ["white" if inside else "black"]
        words = next(q for q in e.symbols if store.text(q, store.KEY) == "|".join(key[:-1]))
        assert words.InstanceDefinition.Name == "MC View Tag" and abs(words.InstanceXform[0, 1]) < 1e-9 and words.InstanceXform[0, 0] > 0
        tip, base = sd.Point3d(0, glyphs.VIEW_H, 0), sd.Point3d(0, 0, 0)
        tip.Transform(o.InstanceXform), base.Transform(o.InstanceXform)
        z = b.entries[key[1]].d.z                                    # it points where the drawing looks, away from its words
        way = ((tip.X - base.X) / k / glyphs.VIEW_H, (tip.Y - base.Y) / k / glyphs.VIEW_H)
        assert math.hypot(way[0] + z[0], way[1] + z[1]) < 1e-3, (way, z)
        w = words.InsertionPoint
        d = ((base.X - w.X) / k, (base.Y - w.Y) / k)
        assert abs(d[0] * way[1] - d[1] * way[0]) < 1e-3 and 0.15 < d[0] * way[0] + d[1] * way[1] < 0.3, d
        if kind == "section":                                        # the cut line runs through the triangle's base, square to it
            c = next(q for q in e.symbols if store.text(q, store.KEY) == "|".join(key[:-1]) + "|line").Geometry
            u = ((c.PointAtEnd.X - c.PointAtStart.X) / k, (c.PointAtEnd.Y - c.PointAtStart.Y) / k)
            assert abs(u[0] * way[0] + u[1] * way[1]) < 1e-3 and 0.7 < math.hypot(*u) < 0.8
            f = 0.5 * glyphs.VIEW_W / math.hypot(*u)
            assert math.hypot(c.PointAtStart.X + u[0] * f * k - base.X, c.PointAtStart.Y + u[1] * f * k - base.Y) < 1e-3 * k
    assert n == {"interior": 1, "elevation": 4, "section": 4}, n
    # a set from before: circles with arrows, one of them moved by hand
    at = {}
    for o in list(e.symbols):
        new = o.InstanceDefinition.Name if isinstance(o, sd.InstanceObject) else ""
        if new in symbols.FORMER:
            old = glyphs.Glyph(symbols.FORMER[new][0], (-0.25, -0.25, 0.25, 0.25), [(glyphs.circle(0, 0, 0.25), "Callouts")])
            o.InstanceDefinition = H.doc.InstanceDefinitions[symbols.block(H.doc, old)]
            if new == "MC View Tag":
                at[store.text(o, store.KEY)] = o
    key, o = sorted(at.items())[0]
    H.doc.Objects.Transform(o.Id, sd.Transform.Translation(3 * k, 0, 0), True)
    where = dict((i, H.doc.Objects.FindId(q.Id).InsertionPoint) for i, q in at.items())
    refresh.run(H.doc)
    now = dict((store.text(q, store.KEY), q) for q in plan().symbols)
    assert len(now) == len(plan().symbols)
    for i, p in where.items():
        assert now[i].InstanceDefinition.Name == "MC View Tag" and now[i].InsertionPoint.DistanceTo(p) < 1e-3 * k, i
        assert now[i + "|to"].InstanceDefinition.Name in glyphs.ARROWS.values()
    refresh.run(H.doc)
    assert dict((store.text(q, store.KEY), q.Id) for q in plan().symbols) == dict((i, q.Id) for i, q in now.items())


def test_drawing_moves_to_another_sheet():
    H = made()
    a, b = page(H, "A-301"), page(H, "A-101")
    o = next(iter(a.details.values()))
    did = store.text(o, store.ID)
    at = o.Attributes.Duplicate()
    at.ViewportId = b.view.MainViewport.Id                            # cut and paste of the detail onto the plan sheet
    H.doc.Objects.ModifyAttributes(o.Id, at)
    refresh.relink(H.doc)
    n, s = book(H).places()[did]
    assert s == "A-101"
    assert says(symbol(by_title(H, "First floor plan"), "call|{}|a".format(did))) == (str(n), "A-101")
    refresh.run(H.doc)
    assert [x.code for x in issues(H) if x.level == check.STOP] == []


def test_section_line():
    H = made()
    e = by_title(H, "Section A")
    board0, y0 = e.d.board, e.d.origin[1]
    H.move(e.cutline.Id, 0, 3)
    r = refresh.run(H.doc)
    assert [x.d.title for x in r.drawn] == ["Section A"]
    e = by_title(H, "Section A")
    assert e.d.board == board0 and abs(e.d.origin[1] - y0 - 3) < 1e-9
    edit.change(H.doc, e.id, flip=True)
    e = by_title(H, "Section A")
    near(e.d.z, (0, 1, 0))
    H.doc.Objects.Delete(e.cutline.Id)
    r = refresh.run(H.doc)
    assert any("section line was deleted" in n for n in r.notes)
    assert by_title(H, "Section A").lines


def test_scale_change():
    H = made()
    e = by_title(H, "First floor plan")
    n_lines, tag = len(e.lines), symbol(e, "tag|door")
    edit.change(H.doc, e.id, scale=96)
    e = by_title(H, "First floor plan")
    p = page(H, "A-101")
    pl = p.sheet.placed[0]
    assert abs(pl.scale - 96) < 1e-6 and abs(len(e.lines) - n_lines) < 3
    k = e.d.scale / 12.0
    near([abs(H.doc.Objects.FindId(tag.Id).InstanceXform[2, 2])], [k])      # tags are as large on paper as before
    # no line of the old scale was taken for one of his
    assert not [o for o in H.doc.Objects.live() if o.Attributes.LayerIndex == store.layer(H.doc, "Cut") and not store.text(o, store.ID)]
    title = next(o for o in p.symbols if store.text(o, store.PART) == store.TITLE and o.Attributes.GetUserString("Scale"))
    assert title.Attributes.GetUserString("Scale") == "1/8\" = 1'-0\""


def test_resized_detail_is_his():
    H = made()
    p = page(H, "A-101")
    o = next(iter(p.details.values()))
    o.Geometry.IsProjectionLocked = False
    H.doc.Objects.Transform(o.Id, sd.Transform.Scale(sd.Point3d.Origin, 0.5, 0.5, 1.0), True)
    before = p.view.GetDetailViews()[0].Geometry.GetBoundingBox(True)
    H.box(50, 10, 0, 60, 12, 3)
    refresh.run(H.doc)
    after = page(H, "A-101").view.GetDetailViews()[0].Geometry.GetBoundingBox(True)
    near((before.Max.X, before.Max.Y), (after.Max.X, after.Max.Y))
    assert issues(H, "cut-off")


def test_schedule_follows_and_keeps_typing():
    H = made()
    e, c = cell(H, "Window schedule", "A", "u")
    g = e.cells[c].Geometry.Duplicate()
    g.PlainText = "0.28"
    H.doc.Objects.Replace(e.cells[c].Id, g)
    w = next(o for o in H.doc.Objects.live() if meta.get(o, meta.ASSEMBLY) == "Window - Casement")
    q = cell(H, "Window schedule", "A", "qty")
    assert board.plain(q[0].cells[q[1]]) == "5"
    at = w.Attributes.Duplicate()
    at.SetUserString(meta.PARAMS, at.GetUserString(meta.PARAMS).replace('"width": 30.0', '"width": 36.0'))
    H.doc.Objects.ModifyAttributes(w.Id, at)
    refresh.run(H.doc)
    e, c = cell(H, "Window schedule", "A", "qty")
    assert board.plain(e.cells[c]) == "4"
    assert board.plain(e.cells["A|u"]) == "0.28"
    assert "F" in [board.plain(o) for k, o in e.cells.items() if k.endswith("|mark")]        # the changed window has a letter of its own
    p = page(H, "A-601")
    pl = next(x for x in p.sheet.placed if x.drawing == e.id)
    near([pl.rect[3] - pl.rect[1]], [layouts.paper_size(e.d, 1 / 12.0)[1]], 1e-3)               # the frame grew with the table
    # a typed cell that differs from the model
    e, c = cell(H, "Window schedule", "B", "sill")
    g = e.cells[c].Geometry.Duplicate()
    g.PlainText = "4'-0\""
    H.doc.Objects.Replace(e.cells[c].Id, g)
    refresh.run(H.doc)
    e, c = cell(H, "Window schedule", "B", "sill")
    assert board.plain(e.cells[c]) == "4'-0\"" and any("the model says '5'-0\"'" in x.message for x in issues(H, "typed"))


def test_door_deleted():
    H = made()
    door = next(o for o in H.doc.Objects.live() if (meta.get(o, meta.ASSEMBLY) or "").startswith("Door"))
    H.doc.Objects.Delete(door)
    assert issues(H, "tag")
    refresh.run(H.doc)
    assert not issues(H, "tag") and not issues(H, "no-tag")
    e = by_title(H, "Door schedule")
    assert sorted(board.plain(o) for k, o in e.cells.items() if k.endswith("|mark") and not k.startswith("#")) == ["102", "103", "104", "105"]


def test_set_mark():
    H = made()
    f = refresh.Facts(H.doc)
    k, i = f.kinds["window"], next(x for x in f.items["window"] if x.mark == "A")
    try:
        edit.set_mark(H.doc, f, k, i, "B")
        assert False
    except ValueError as ex:
        assert "already" in str(ex)
    assert edit.set_mark(H.doc, f, k, i, "W1") == 5
    refresh.run(H.doc, only=[])
    e = by_title(H, "First floor plan")
    assert len([o for o in e.symbols if o.Attributes.GetUserString("Mark") == "W1"]) == 5
    assert not [x for x in issues(H) if x.level == check.STOP]


def test_failed_drawing_keeps_the_old_one():
    H = made()
    e = by_title(H, "First floor plan")
    before = sorted((store.text(o, store.KEY), str(o.Id)) for o in e.lines)
    H.box(5, 3, 0, 7, 5, 3, role="cabinet")
    H.doc.Objects.fail_after = 2
    r = refresh.run(H.doc)
    assert [x.d.title for x, _ in r.failed] and "trouble" in r.failed[0][1]
    bad = r.failed[0][0].d.title
    if bad == "First floor plan":
        e = by_title(H, bad)
        assert sorted((store.text(o, store.KEY), str(o.Id)) for o in e.lines) == before
    assert any("could not be drawn" in x.message for x in issues(H, "failed"))
    r = refresh.run(H.doc)
    assert not r.failed and not issues(H, "failed")


def test_failed_setup_leaves_nothing():
    sys.modules["scriptcontext"].sticky.clear()
    H = sh.cottage()
    n = len(H.doc.Objects.live())
    real = layouts.add_detail
    calls = []

    def bad(*a):
        calls.append(1)
        if len(calls) == 4:
            raise RuntimeError("no")
        return real(*a)
    layouts.add_detail = bad
    try:
        setup.make(H.doc)
        assert False
    except RuntimeError:
        pass
    finally:
        layouts.add_detail = real
    assert not H.doc.Views.pages and len(H.doc.Objects.live()) == n


def test_detail_and_interior():
    H = made()
    s = by_title(H, "Section A")
    u, v, _ = s.d.local((44, 0, 10))
    setup.add(H.doc, levels.region(s.d, (u - 2, v - 3, u + 2.5, v + 1), "Roof edge"))
    f = refresh.Facts(H.doc)
    d = Drawing(kind="interior", title="Kitchen", depth=11.0, source={"type": "line", "v": levels.room_height(f.levels, 0.0, f.box, f.inch)})
    d.ends = ((0.5, 5, 0), (18, 5, 0))
    setup.add(H.doc, d)
    where = book(H).places()
    roof = by_title(H, "Roof edge")
    assert where[roof.id] == (1, "A-501") and where[d.id] == (1, "A-401")
    c = [o for o in by_title(H, "Section A").symbols if isinstance(o, sd.InstanceObject) and store.text(o, store.KEY) == "call|" + roof.id]
    assert says(c[0]) == ("1", "A-501")
    assert says(symbol(by_title(H, "First floor plan"), "call|{}|a".format(d.id))) == ("1", "A-401")
    H.move(by_title(H, "Section A").cutline.Id, 0, 1)
    r = refresh.run(H.doc)
    assert set(e.d.title for e in r.drawn) == set(["Section A", "Roof edge"])          # the detail follows its section
    e = by_title(H, "Section A")
    setup.remove(H.doc, book(H), book(H).entries[e.id])
    refresh.run(H.doc, only=[])
    assert not any(e.id in (store.text(o, store.KEY) or "") for o in by_title(H, "First floor plan").symbols)
    assert any("part of was deleted" in n for n in refresh.run(H.doc).notes)


def test_house_views_are_used():
    """Levels and section planes of the house starter (PR 20) are taken as they are."""
    sys.modules["scriptcontext"].sticky.clear()
    H = sh.cottage()
    H.doc.Strings.SetString("mindcanvas", "levels", '[{"name": "Grade", "z": -8, "wall": null}, {"name": "Level 1", "z": 0, "wall": 109.1}, '
                                                    '{"name": "Level 2", "z": 121.7, "wall": 109.1}]')
    a = sd.Attributes()
    a.SetUserString("mc.section", "Section - A")
    a.SetUserString("mc.clip", "cut")
    o = sd.ClippingPlaneObject(H.doc, sd.ClipGeometry(sd.Plane(sd.Point3d(22, 9, 5), sd.Vector3d(0, 1, 0))), a)
    H.doc.Objects.all[o.Id] = o
    setup.make(H.doc)
    t = sorted(e.d.title for e in book(H).entries.values())
    assert "Level 1 plan" in t and "Level 2 plan" not in t and "Section A" in t and "Section B" not in t, t     # nothing stands on level 2 yet
    s = by_title(H, "Section A")
    near(s.d.z, (0, -1, 0))
    near([s.d.origin[1]], [9])
    assert symbol(by_title(H, "Level 1 plan"), "call|{}|a".format(s.id)) is not None


def test_board_clash():
    H = made()
    e = by_title(H, "First floor plan")
    x0, y0, x1, y1 = e.d.board_crop()
    note = H.doc.Objects.Add(sd.LineCurve(sd.Point3d(x0 + 5, y0 + 5, 0), sd.Point3d(x0 + 9, y0 + 5, 0)), sd.Attributes())
    H.box(-160, 0, 0, -150, 10, 8)                                      # a barn far away: every plan and elevation gets much wider
    refresh.run(H.doc)
    bs = [x.d.board_crop() for x in book(H).entries.values()]
    assert all(placing.overlap(a, b) == 0 for i, a in enumerate(bs) for b in bs[i + 1:])
    e = by_title(H, "First floor plan")
    q = H.doc.Objects.FindId(note).Geometry.P[0]
    c = e.d.board_crop()
    assert c[0] <= q.X <= c[2] and c[1] <= q.Y <= c[3]                    # his line went along with the drawing
    for p in book(H).pages:
        for pl in p.sheet.placed:
            assert layouts.off_by(H.doc, p.details[pl.detail], book(H).entries[pl.drawing].d)[0] < 1e-6


def test_title_block_of_his_own():
    H = made()
    t = sd.TextEntity.Create('%<UserText("block","SHEET NO","","")>%', sd.Plane.WorldXY, None, False, 0, 0)
    u = sd.TextEntity.Create('%<UserText("block","Project","","")>%', sd.Plane.WorldXY, None, False, 0, 0)
    border = sd.PolylineCurve([sd.Point3d(*p) for p in ((0, 0), (3, 0), (3, 2), (0, 2), (0, 0))])            # drawn in feet
    H.doc.InstanceDefinitions.Add("My title block", "", sd.Point3d.Origin, [border, t, u], [sd.Attributes() for _ in range(3)])
    store.set_project(H.doc, "Project name", "Lake house")
    from mindcanvas.cmd import sheets as cmd
    cmd.use_block(H.doc, "My title block")
    for p in book(H).pages:
        o = [x for x in p.symbols if store.text(x, store.PART) == store.BLOCK]
        assert len(o) == 1 and o[0].InstanceDefinition.Name == "My title block"
        assert o[0].Attributes.GetUserString("SHEET NO") == p.sheet.number and o[0].Attributes.GetUserString("Project") == "Lake house"
        near([o[0].Geometry.GetBoundingBox(True).Max.X], [36])
    page(H, "A-101").view.PageName = "A-111 Ground floor"
    refresh.relink(H.doc)
    assert page(H, "A-111").symbols and any(o.Attributes.GetUserString("SHEET NO") == "A-111" for o in page(H, "A-111").symbols)


def test_new_kind():
    """Anything can join tags, schedules and the check with one register() call."""
    def read(doc, lib, levels_):
        return [kinds.Item(str(o.Id), "island", (6, 9, 3), (0, 1, 0), 1.5, 0, {"what": "Island"}, o) for o in doc.Objects.live()
                if o.Attributes.GetUserString("fixture") == "1"]
    kinds.register(kinds.Kind("fixture", "fixture", "Fixture schedule", [tables.Column("mark", "Mark", 0.6), tables.Column("what", "Fixture", 2.0)], read,
                              scheme="number", prefix="P", tag_on=("plan",)))
    try:
        sys.modules["scriptcontext"].sticky.clear()
        H = sh.cottage()
        H.box(5, 8, 0, 7, 9, 3, role="cabinet", fixture="1")
        setup.make(H.doc)
        assert symbol(by_title(H, "First floor plan"), "tag|fixture").Attributes.GetUserString("Mark") == "P1"
        assert "Island" in [board.plain(o) for o in by_title(H, "Fixture schedule").cells.values()]
    finally:
        kinds._KINDS.pop("fixture")


def test_live_out_of_date():
    H = made()
    e = by_title(H, "Section B")
    o = H.doc.Objects.FindId(H.box(33, 14, 0, 35, 16, 2.0, role="cabinet"))
    watch._on_object(o, H.doc)
    st = watch.stale(H.doc)
    assert by_title(H, "First floor plan").id in st and e.id not in st
    refresh.run(H.doc)
    assert not watch.stale(H.doc)


# -- the check -------------------------------------------------------------------------------------------------------------------------
def test_check_messages():
    P, S = links.Placed, links.Sheet
    s = check.Snapshot(
        sheets=[S("1", "A-101", "Plan", 0, placed=[P("d", "p", (0, 0, 10, 10), 1, 48)]), S("2", "A-101", "Plan copy", 1),
                S("3", "", "Page 3", 2, placed=[P("e", "s", (0, 0, 10, 10), 1, 96)])],
        views=[check.View("p", "First floor plan", stale="the model changed"), check.View("s", "Section A", scale=48), check.View("x", "Section B")],
        callouts=[check.Callout("p", "s", ("1", "A-300"), ("1", "Page 3")), check.Callout("p", "gone", ("2", "A-300"), ("-", "-")),
                  check.Callout("p", "x", ("-", "-"), ("-", "-"))],
        things=[check.Thing("1", "door", "101", "a", tagged_on=["p"], seen_on=["p"], said=[("101", 9)]),
                check.Thing("2", "door", "101", "b", tagged_on=[], seen_on=["p"]),
                check.Thing("3", "window", "A", "a", tagged_on=["p"], seen_on=["p"], said=[("B", 7)], by_type=True)],
        texts={"1": [check.Text((0, 0, 1, 1), "101"), check.Text((0.5, 0.5, 2, 2), "A"), check.Text((35.5, 5, 37, 6), "NOTE")]},
        project={"Project name": "", "Client": "x"})
    m = [i.message for i in check.run(s)]
    for part in ("2 sheets are numbered A-101", "The layout 'Page 3' has drawings and no sheet number", "First floor plan on A-101 is out of date: the model changed",
                 "shown at 1:96 and was drawn for 1:48", "Section B is not on any sheet", "says 1/A-300; Section A is 1/Page 3",
                 "points to a drawing that was deleted", "Section B is called out on First floor plan and is not on any sheet", "2 doors share the number 101",
                 "Door 101 has no tag on any plan", "The tag of window A says B", "'101' and 'A' overlap", "'NOTE' runs off the paper",
                 "The title block has no project name yet"):
        assert any(part in x for x in m), (part, m)
    levels_ = [i.level for i in check.run(s)]
    assert levels_ == sorted(levels_, key=[check.STOP, check.LOOK].index)


def test_check_steps_fix():
    H = made()
    page(H, "A-102").view.PageName = "A-101 Roof plan"
    H.box(5, 3, 0, 7, 5, 3, role="cabinet")
    codes = set(x.code for x in issues(H))
    assert "sheet-number" in codes and "stale" in codes
    for code in ("sheet-number", "stale"):
        edit.fix(H.doc, issues(H, code)[0])
    assert not [x for x in issues(H) if x.level == check.STOP], issues(H)
    blanks = issues(H, "blank")
    assert any("Hardware is empty for 101" in x.message for x in blanks) and any("U-factor" in x.message for x in blanks)


def test_existing_files():
    """A model without sheets is read, never written."""
    H = sh.cottage()
    a = len(H.doc.Objects.live()), dict(H.doc.Strings.d), len(H.doc.Layers)
    assert refresh.relink(H.doc) == 0
    watch._meet(H.doc)
    store.read(H.doc)
    assert a == (len(H.doc.Objects.live()), dict(H.doc.Strings.d), len(H.doc.Layers))
    H.doc.Views.AddPageView("A-9 mine", 36, 24)                        # his own layouts stay out of it
    setup.make(H.doc)
    assert "A-9 mine" in [v.PageName for v in H.doc.Views.pages]


if __name__ == "__main__":
    names = sys.argv[1:] or [n for n in list(globals()) if n.startswith("test_")]
    bad = 0
    for name in names:
        try:
            globals()[name]()
            print("ok   " + name)
        except Exception:
            bad += 1
            print("FAIL " + name)
            traceback.print_exc()
    print("{} of {} passed".format(len(names) - bad, len(names)))
    sys.exit(1 if bad else 0)
