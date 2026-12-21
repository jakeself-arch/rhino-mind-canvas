"""The sheets of the house starter: MCHouse with the drawing set tools, on their stand-in document (sheet_doc.py).
In a version without those tools it only checks that MCHouse goes on without them.

    python tests/offline/test_house_sheets.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

if not os.path.isfile(os.path.join(HERE, "..", "..", "mindcanvas", "sheets", "setup.py")):     # an empty folder can stay behind
    sys.path[:0] = [os.path.join(HERE, "fake"), os.path.join(HERE, "..", "..")]
    from mindcanvas.house import sheets
    assert sheets.tools() is None
    print("1 of 1 passed: no drawing set tools in this version, and MCHouse goes on without them.")
    sys.exit(0)

import sheet_doc as sd                                                  # noqa: E402
import sheet_house as sh                                                # noqa: E402
from mindcanvas import library                                          # noqa: E402
from mindcanvas.house import sheets, spec, views as hviews              # noqa: E402
from mindcanvas.sheets import layouts, numbering, placing, refresh, setup, store, watch     # noqa: E402

for event in ("AddRhinoObject", "DeleteRhinoObject", "UndeleteRhinoObject", "ReplaceRhinoObject", "ModifyObjectAttributes", "CloseDocument"):
    setattr(sd.Rhino.RhinoDoc, event, sd.Any())
sd.Rhino.RhinoApp.Idle = sd.Any()
lib, cfg = library.Library(), spec.config()


def starter(doc=None, **choices):
    """A document as MCHouse leaves it, as far as the sheets look."""
    if doc is None:
        sys.modules["scriptcontext"].sticky.clear()
        doc = sd.Doc()
        doc.Views.ActiveView = doc.Views.model[0]
    s = spec.make(cfg, lib, choices)
    doc.Strings.SetString("mindcanvas", "levels", json.dumps(s.levels))
    return doc


def book(doc):
    return store.read(doc)


def numbers(doc):
    return [(p.sheet.number, p.sheet.title) for p in book(doc).pages]


def on_paper(doc):
    """Every drawing sits right in its detail, inside the sheet's area, and beside the others."""
    b = book(doc)
    for p in b.pages:
        area, rects = numbering.Frame(p.sheet.w, p.sheet.h).area, []
        for pl in p.sheet.placed:
            assert layouts.off_by(doc, p.details[pl.detail], b.entries[pl.drawing].d)[0] < 1e-6
            r = pl.rect
            assert r[0] >= area[0] - 1e-6 and r[1] >= area[1] - 1e-6 and r[2] <= area[2] + 1e-6 and r[3] <= area[3] + 1e-6, (p.sheet.number, r, area)
            assert all(placing.overlap(r, q) == 0 for q in rects), p.sheet.number
            rects.append(r)


def day_one():
    doc = starter()
    new, notes, empty = sheets.make(doc, cfg)
    assert empty and not notes, notes
    assert numbers(doc) == [("A-001", "Cover sheet"), ("A-101", "Level 1 plan"), ("A-102", "Level 2 plan"), ("A-103", "Roof plan"),
                            ("A-201", "Exterior elevations"), ("A-202", "Exterior elevations")], numbers(doc)
    assert len(new) == 6 and doc.Views.ActiveView is doc.Views.model[0], "you are still in the model"
    b = book(doc)
    ds = [e for e in b.entries.values() if not e.d.table]
    assert len(ds) == 7 and all(e.d.scale == 48 and not e.lines for e in ds), ds
    assert sorted(b.entries[pl.drawing].d.source["side"] for p in b.pages if p.sheet.number.startswith("A-2") for pl in p.sheet.placed) == ["E", "N", "S", "W"]
    on_paper(doc)
    assert not watch.stale(doc) and watch.is_on(), "nothing says out of date on day one"
    assert hviews.planes(doc) == [], "no section planes before there is something to cut"


def twice():
    doc = starter()
    sheets.make(doc, cfg)
    before = (numbers(doc), len(doc.Objects.live()))
    new, notes, empty = sheets.make(doc, cfg)
    assert empty and not new and not notes and (numbers(doc), len(doc.Objects.live())) == before


def walls_fill_them():
    """The house he draws, near the origin or away from it: SH fills the same sheets and adds sections and schedules."""
    for dx, dy in ((0, 0), (-22, -13), (300, 120)):
        doc = starter()
        sheets.make(doc, cfg)
        details = sorted(k for p in book(doc).pages for k in p.details)
        H = sh.cottage(doc)
        for o in list(doc.Objects.live()):
            if o.Attributes.LayerIndex == H.layer:
                doc.Objects.Transform(o.Id, sd.Transform.Translation(dx, dy, 0), True)
        made = setup.make(doc)
        assert not made.report.failed and not made.notes, (made.report.failed, made.notes)
        assert numbers(doc) == [("A-001", "Cover sheet"), ("A-101", "Level 1 plan"), ("A-102", "Level 2 plan"), ("A-103", "Roof plan"),
                                ("A-201", "Exterior elevations"), ("A-202", "Exterior elevations"), ("A-301", "Building sections"), ("A-601", "Schedules")], numbers(doc)
        b = book(doc)
        assert set(details) <= set(k for p in b.pages for k in p.details), "the sheets he had are the same ones"
        for e in b.entries.values():
            assert e.d.table or e.lines or e.d.title == "Level 2 plan", e.d.title
        on_paper(doc)
        bs = [e.d.board_crop() for e in b.entries.values()]
        assert all(placing.overlap(a, c) == 0 for i, a in enumerate(bs) for c in bs[i + 1:])


def heights_and_stories_follow():
    doc = starter()
    sheets.make(doc, cfg)
    starter(doc, ceiling=144)
    new, notes, _ = sheets.make(doc, cfg)
    z = dict((e.d.title, e.d.source["z"]) for e in book(doc).entries.values() if e.d.source.get("type") == "level")
    want = [l["z"] for l in spec.make(cfg, lib, {"ceiling": 144}).levels if l["wall"]]
    assert not new and not notes and abs(z["Level 2 plan"] * 12 - want[1]) < 1e-6, (new, notes, z)
    starter(doc, stories=3)
    new, notes, _ = sheets.make(doc, cfg)
    assert new == ["A-104 Level 3 plan"], new
    starter(doc, stories=1)
    new, notes, _ = sheets.make(doc, cfg)
    assert not new and len(notes) == 2 and "A-102 shows Level 2" in notes[0], notes


def one_undo_closes_them():
    doc = starter()
    sheets.make(doc, cfg)
    assert [n for n, _ in doc.undo_events] == ["Mind Canvas sheets"]
    doc.undo_events[0][1](None, sd.types.SimpleNamespace(CreatedByRedo=False))
    sys.modules["Rhino"].Commands.Command = sd.types.SimpleNamespace(InCommand=lambda: False, EndCommand=sd.Any())
    watch._on_idle()
    assert numbers(doc) == []


def a_model_gets_the_whole_set():
    doc = starter()
    sh.cottage(doc)
    asked = []
    real, hviews.make_sections = hviews.make_sections, asked.append
    try:
        new, notes, empty = sheets.make(doc, cfg)
    finally:
        hviews.make_sections = real
    assert asked == [doc] and not empty and not notes
    assert [n.split()[0] for n in new] == ["A-001", "A-101", "A-102", "A-201", "A-301", "A-601"], new
    on_paper(doc)


def a_section_opened_later_is_not_a_second_one():
    doc = starter()
    sh.cottage(doc)
    setup.make(doc)
    n = len(book(doc).entries)
    for name, d in (("Section - A", (0, 1, 0)), ("Section - B", (-1, 0, 0))):          # what MCView makes
        a = sd.Attributes()
        a.SetUserString("mc.section", name)
        a.SetUserString("mc.clip", "cut")
        o = sd.ClippingPlaneObject(doc, sd.ClipGeometry(sd.Plane(sd.Point3d(22, 13, 5), sd.Vector3d(*d))), a)
        doc.Objects.all[o.Id] = o
    sheets.kept_apart(doc, ["Section - A", "Section - B"])
    made = setup.make(doc)
    assert not made.drawings and len(book(doc).entries) == n


def it_fails_alone():
    """A drawing set that can't make its sheets leaves no half set behind."""
    doc = starter()
    doc.Objects.fail_after = 3
    try:
        sheets.make(doc, cfg)
        raise SystemExit("should have failed")
    except RuntimeError:
        pass
    assert numbers(doc) == [] and not book(doc).entries


failed = 0
tests = (day_one, twice, walls_fill_them, heights_and_stories_follow, one_undo_closes_them, a_model_gets_the_whole_set,
         a_section_opened_later_is_not_a_second_one, it_fails_alone)
for t in tests:
    try:
        t()
        print("ok   " + t.__name__)
    except Exception:
        import traceback
        failed += 1
        print("FAIL {}\n{}".format(t.__name__, traceback.format_exc()))
print("{} of {} passed".format(len(tests) - failed, len(tests)))
sys.exit(1 if failed else 0)
