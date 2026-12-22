"""What one click takes: the Rhino group every part goes into.

Rhino selects whole groups. A window's parts belong to its wall (mc.driver = the wall), but they get a group of
their own, together with the window's line, so a click takes the window and Rhino's own Move, Copy and gumball
carry the line along (live mode then rebuilds the wall).

    group_of(doc, part, driver_id, index)   the group a part goes into (engine._bake)
    join(doc, obj, index)                   put an object that is in the model into a group, once
    drop(doc, kind, driver_id)              delete an assembly's empty group
    members(doc, driver)                    ids of everything one click on it takes
    upgrade(doc)                            regroup what an older version built; no rebuild
"""

import System

from . import docutil, meta
from .openings import core

OPENING_TEXT = meta.EXTRA_PREFIX + core.OPENING_KEY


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


def drop(doc, kind, driver_id):
    g = doc.Groups.FindName(name(kind, driver_id))
    if g is not None and not g.IsDeleted:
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


def members(doc, d):
    """Ids of what a click on this assembly selects."""
    if core.is_opening(d):
        return [d.Id] + [o.Id for o in opening_parts(doc, d)]
    return [d.Id]


def upgrade(doc):
    """Models built by an older version have their windows in the wall's group. Returns how many objects moved."""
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
    return n
