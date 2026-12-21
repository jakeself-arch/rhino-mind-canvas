"""MCFlip (FP): put the finish side of the selected walls on the other side, or swing the selected doors the next
way (in left, in right, out right, out left). With nothing selected, click one."""

from .. import library, meta, props, safe
from . import pick, ui

KINDS = ("wall", "curtain_wall", "opening", "stair")
SWINGS = [("in", "left"), ("in", "right"), ("out", "right"), ("out", "left")]


def next_swing(swing, hinge):
    now = (str(swing or "in").lower(), str(hinge or "left").lower())
    return SWINGS[(SWINGS.index(now) + 1) % 4] if now in SWINGS else SWINGS[0]


def flip(doc, lib, ds):
    """Returns how many turned. Raises safe.EditFailed when one can't be built (none turns then)."""
    groups = {}
    for d in ds:
        kind, st = meta.get(d, meta.TYPE), props.settings(lib, d)
        if kind == "opening":
            if not props.is_door(lib, d):
                continue
            sw, hi = next_swing(st.get("swing"), st.get("hinge"))
            now = (st.get("swing"), st.get("hinge"))
            for key, new, old in (("swing", sw, now[0]), ("hinge", hi, now[1])):
                if new != old:
                    groups.setdefault((kind, key, new), []).append(d)
        else:
            groups.setdefault((kind, "flip", not st.get("flip")), []).append(d)
    n = 0
    with safe.edit(doc, "Mind Canvas: flip", props.watched(doc, ds), lib):
        for (kind, key, new), some in groups.items():
            f = [x for x in props.fields(kind) if x.key == key][0]
            props.apply(doc, lib, [doc.Objects.FindId(d.Id) for d in some], f, new)
            n += len(some)
    return n


def run():
    doc = ui.doc()
    ds, before = pick.some(doc, "Click a wall or door to flip", KINDS)
    if not ds:
        return ui.Result.Cancel
    try:
        n = flip(doc, library.get(), ds)
    except safe.EditFailed as ex:
        return pick.say_failed(ex)
    if not n:
        ui.say("Windows have nothing to flip. Select a wall or a door.")
    if before:
        pick.keep(doc, [d.Id for d in ds])
    doc.Views.Redraw()
    return ui.Result.Success
