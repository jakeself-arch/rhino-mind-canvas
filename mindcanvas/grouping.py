"""What one click takes: the Rhino group every part goes into.

Rhino selects whole groups. A window's parts belong to its wall (mc.driver = the wall), but they get a group of
their own, together with the window's line, so a click takes the window and Rhino's own Move, Copy and gumball
carry the line along (live mode then rebuilds the wall). The path of a wall or curtain wall is in the group of its parts in
the same way.

    group_of(doc, part, driver_id, index)   the group a part goes into (engine._bake)
    join(doc, obj, index)                   put an object that is in the model into a group, once
    tidy(doc)                               delete empty groups (when a model opens)
    records(doc, wall_id)                   its windows and doors as plain data, for copies
    members(doc, driver)                    ids of everything one click on it takes
    upgrade(doc)                            regroup what an older version built; no rebuild
"""

import System

from . import docutil, meta
from .openings import core

UNSEEN = ("wall", "curtain_wall", core.KIND)        # their line belongs to their group and isn't drawn (pathlines.py)
SHAPED = ("floor", "roof", "stair")                 # so does theirs, when their handles can change it (unseen)
OPENING_TEXT = meta.EXTRA_PREFIX + core.OPENING_KEY


def unseen(d):
    """Nobody needs to see this driver's line. A floor, roof or stair with a curved line shows it: that line is the only thing that
    changes its shape. Straight sides have handles."""
    kind = meta.get(d, meta.TYPE, "wall")
    if kind not in SHAPED:
        return kind in UNSEEN
    from . import openline, outline
    g = d.Geometry
    if not hasattr(g, "TryGetPolyline"):
        return False
    if kind == "stair":
        return openline.points(g, 1.0) is not None
    pts = outline.points(g, 1.0)
    return pts is not None and len(pts) <= outline.MAX_EDGES


def name(kind, driver_id):
    return "MC {} {}".format(kind, str(driver_id)[:8])


def index_of(doc, kind, driver_id):
    return docutil.ensure_group(doc, name(kind, driver_id))


def group_of(doc, part, driver_id, index):
    """index (the assembly's group), or the window's or door's own group for its parts."""
    op = part.extra.get(core.OPENING_KEY) if part.extra else None
    return index_of(doc, core.KIND, op) if op else index


def groups_in(attrs):
    return list(attrs.GetGroupList() or [])


def join(doc, obj, index, only=True):
    """Put obj into the group (only: and out of every other one). True when that changed something."""
    now = groups_in(obj.Attributes)
    if now == [index] or not only and index in now:
        return False
    a = obj.Attributes.Duplicate()
    if only:
        a.RemoveFromAllGroups()
    a.AddToGroup(index)
    doc.Objects.ModifyAttributes(obj, a, True)
    return True


def tidy(doc):
    """Delete the groups of assemblies that are gone. Only when a model opens: Undo must find the group of a deleted wall."""
    for g in list(doc.Groups):
        if g is not None and not g.IsDeleted and (g.Name or "").startswith("MC ") and not doc.Groups.GroupObjectCount(g.Index):
            doc.Groups.Delete(g.Index)


def join_lines(doc, ctx):
    """After a build: every window's line is in the group of its parts."""
    for op in getattr(ctx, "openings", None) or []:
        o = doc.Objects.FindId(op.id)
        if o is not None:
            join(doc, o, index_of(doc, core.KIND, op.id))


def opening_parts(doc, op):
    """The parts of a window or door (they belong to its wall)."""
    return [o for o in doc.Objects.FindByUserString(OPENING_TEXT, str(op.Id), True) or [] if not o.IsDeleted]


def own_parts(doc, driver_id):
    """An assembly's parts without those of its windows and doors."""
    return [o for o in meta.parts_of(doc, driver_id) if not o.Attributes.GetUserString(OPENING_TEXT)]


def left_of(doc, i):
    """The own parts of an assembly whose line may be gone."""
    own = [o for o in doc.Objects.FindByUserString(OPENING_TEXT, str(i), True) or [] if not o.IsDeleted]
    return own or own_parts(doc, i)


def records(doc, host_id):
    """[[type, params], ...]: the windows and doors of a wall, as a copy of it needs them."""
    return _note(core.hosted(doc, host_id))


def _note(openings):
    out = []
    for o in openings:
        prm = meta.params(o)
        prm.pop("ro", None)                 # the size a mass gave it: the copy has no mass
        out.append([meta.get(o, meta.ASSEMBLY), prm])
    return sorted(out, key=lambda r: (float(r[1].get("station", 0.0)), str(r[0])))


def members(doc, d):
    """Ids of what a click on this assembly selects."""
    if core.is_opening(d):
        return [d.Id] + [o.Id for o in opening_parts(doc, d)]
    if unseen(d):
        return [d.Id] + [o.Id for o in own_parts(doc, d.Id)]
    return [d.Id]


def upgrade(doc):
    """What an older version built: its windows are in the wall's group, its walls' lines in none, and nothing knows its
    own id. A model may also have been here, gone back and changed there: what each wall notes is made right again.
    Returns how many objects changed."""
    n, index = 0, {}
    for o in doc.Objects.FindByUserString(meta.KIND, meta.PART_KIND, True) or []:
        op = o.Attributes.GetUserString(OPENING_TEXT)
        if op:
            if op not in index:
                index[op] = index_of(doc, core.KIND, op)
            n += join(doc, o, index[op])
    for op, i in index.items():
        try:
            line = doc.Objects.FindId(System.Guid(op))
        except Exception:
            continue
        if core.is_opening(line):
            n += join(doc, line, i)
    ds, hosted = meta.all_drivers(doc), {}
    for d in ds:
        if core.is_opening(d) and not d.IsDeleted:
            hosted.setdefault(meta.get(d, core.HOST), []).append(d)
    for d in ds:
        if d.IsDeleted:
            continue
        kind = meta.get(d, meta.TYPE, "wall")
        n += meta.write_built(doc, d, meta.joined_ids(d), _note(hosted.get(str(d.Id), ())) if kind in ("wall", "curtain_wall") else None,
                              index_of(doc, kind, d.Id) if kind != core.KIND and unseen(d) else None)
    return n
