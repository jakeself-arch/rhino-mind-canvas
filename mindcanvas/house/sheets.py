"""The house's sheets, made by the drawing set tools (mindcanvas/sheets, MCSheets). Nothing here draws a sheet itself, and
without those tools MCHouse simply has no Sheets option.

    make(doc, cfg)     a cover, a sheet for each plan, the roof plan and the elevations, also before anything is built
    kept_apart(...)    a section that MCSheets already drew isn't drawn again because MCView opened it

In an empty model the drawings are laid out for the house of library/house.json ("views": "house"), so each has its place
and scale. They hold no lines until there are walls. MCSheets (SH) then fills them and adds what depends on the model: the
building sections, through the middle of the house, and the schedules."""

from . import levels as named
from . import spec, views

ROOF_IN = 8 * 12.0          # room for a roof over the plates; four elevations then come at 1/4", or 3/16" with 12' ceilings
LAYER = "MindCanvas Drawing Set"        # sheets/store.py ROOT
EMPTY_PARTS = ("cover", "plans", "elevations")


def tools():
    """The modules of the drawing set, or None when this version doesn't have them."""
    try:
        from ..sheets import refresh, setup, store, watch
        return refresh, setup, store, watch
    except ImportError:
        return None
    except Exception as ex:             # a drawing set that can't load is no reason for MCHouse not to work
        print("Mind Canvas house starter, no sheets: {}".format(ex))
        return None


def drawings(doc):
    """The drawings this file has on its sheets ([] without the tools)."""
    if doc.Layers.FindByFullPath(LAYER, -1) < 0:
        return []
    t = tools()
    return t[2].read(doc).drawings if t else []


def planned(cfg, levels, inch):
    """[(low corner, high corner)] in model units of the house that isn't there yet: a block for each story and one for
    the roof."""
    w, d = [spec.inches(v, "House size") / 2 for v in cfg["views"]["house"]]
    out = [((-w, -d, l["z"]), (w, d, l["z"] + l["wall"])) for l in levels if l.get("wall")]
    if out:
        top = out[-1][1][2]
        out.append(((-w, -d, top), (w, d, top + ROOF_IN)))
    return [tuple(tuple(v * inch for v in p) for p in b) for b in out]


def _stand_in(facts, watch, blocks):
    """Lay the drawings out as if the planned house stood there. The refresh after it reads the model again, so
    everything counts as changed then."""
    for n, (a, b) in enumerate(blocks):
        corners = [(x, y, z) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])]
        facts.seen.append(watch.Seen("house {}".format(n), "house {}".format(n), corners, False))
    facts.box = watch.model_box(facts.seen)
    for L in facts.levels:
        L.walls = True


def make(doc, cfg, progress=None):
    """(new sheets, notes, whether the model was empty). Inside a command, after apply.run."""
    refresh, setup, store, watch = tools()
    facts = refresh.Facts(doc)
    empty = facts.box is None
    if empty:
        _stand_in(facts, watch, planned(cfg, named(doc), facts.inch))
    else:
        views.make_sections(doc)
    view = doc.Views.ActiveView
    watch.enable()              # it also closes the new layouts when the command is undone
    made = setup.make(doc, EMPTY_PARTS if empty else setup.PARTS, facts=facts, progress=progress)
    if view is not None:
        doc.Views.ActiveView = view
    notes = list(made.notes) + ["{} could not be drawn: {}".format(e.d.title, m) for e, m in made.report.failed]
    book, now = store.read(doc), [l["name"] for l in named(doc)]
    for p in book.pages:
        for pl in p.sheet.placed:
            src = book.entries[pl.drawing].d.source if pl.drawing in book.entries else {}
            if src.get("type") == "level" and str(src.get("name")).startswith("Level ") and src["name"] not in now:
                notes.append("{} shows {}, which this house no longer has. Delete that layout if you don't need it.".format(
                    p.sheet.number, src["name"]))
    return ["{} {}".format(p.sheet.number, p.sheet.title) for p in made.pages], notes, empty


def kept_apart(doc, names):
    """Section planes named `names` were just made by MCView. A set that has its building sections already keeps those."""
    if any(d.kind == "section" and d.source.get("type") == "line" for d in drawings(doc)):
        from ..sheets.model import Drawing
        t = tools()
        for n in names:
            t[1].remember_removed(doc, Drawing(kind="section", source={"type": "clip", "name": n}))
