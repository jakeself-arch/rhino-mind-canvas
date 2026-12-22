"""Give walls that are already in the model the light brick (MCLightBrick), and change nothing else of them.

    swap(doc, lib, driver_obj) -> Swap
    walls(doc)                    the wall drivers whose brick is still the old kind

Models made before the light brick hold an object for every brick, joint and metal tie. They open and draw as
they always did; a wall gets the new brick when it is rebuilt, or here. The new bricks are worked out and added
first. Only when all of them are in the model do the old ones and the ties go; when anything fails on the way the
wall keeps what it had. Studs, windows, lintels and flashing are not touched. The caller owns the undo record
(cmd/lightbrick.py: one for all walls).
"""

import time

import System
import Rhino

from . import components, docutil, engine, kinds, library, live, meta
from .components import masonry


class Swap(object):
    def __init__(self, driver_id, before=0, after=0, seconds=0.0, problem=None):
        self.driver_id, self.before, self.after = driver_id, before, after
        self.seconds, self.problem = seconds, problem

    @property
    def changed(self):
        return self.problem is None and self.after > 0


def is_brick(role):
    return bool(role) and (role.startswith(("brick", "mortar")) or role == "weep")


def old_parts(doc, driver_id):
    """The bricks, joints, weeps and ties of a wall, whichever kind they are."""
    return [o for o in meta.parts_of(doc, driver_id) if is_brick(meta.get(o, meta.ROLE))]


def _is_light(parts):
    return not any(isinstance(o, Rhino.DocObjects.InstanceObject) or meta.get(o, meta.ROLE) == "brick_tie"
                   for o in parts)


def walls(doc):
    out = []
    for d in meta.all_drivers(doc, "wall"):
        ps = old_parts(doc, d.Id)
        if ps and not _is_light(ps):
            out.append(d)
    return out


def _params(params, bands):
    """The wall's params without what only the old brick understood."""
    out = dict(params)
    ov = dict((k, dict(v)) for k, v in (params.get("overrides") or {}).items())
    for b in bands:
        for k in masonry.OLD_OPTIONS:
            ov.get(b.name, {}).pop(k, None)
        if not ov.get(b.name, True):
            del ov[b.name]
    if ov:
        out["overrides"] = ov
    else:
        out.pop("overrides", None)
    return out


def swap(doc, lib, driver_obj):
    t0 = time.time()
    lib = lib or library.get()
    did = driver_obj.Id
    old = old_parts(doc, did)
    if not old:
        return Swap(did, problem="this wall has no bricks")
    if _is_light(old):
        return Swap(did, len(old), problem="its brick is light already")
    new = []
    deleted = []
    with live.quiet():
        try:
            params, ctx, parts = _parts(doc, lib, driver_obj)
            if not parts:
                raise ValueError("no bricks came out")
            gidx = docutil.ensure_group(doc, engine._group_name("wall", did))
            for p in parts:
                i = engine._bake(doc, ctx, p, did, gidx)
                if i == System.Guid.Empty:
                    raise ValueError("Rhino could not add a '{}' part".format(p.role))
                new.append(i)
            for o in old:
                if not doc.Objects.Delete(o, True):
                    raise ValueError("an old brick could not be removed; is its layer locked?")
                deleted.append(o)
            if params != meta.params(driver_obj):
                meta.write_driver(doc, driver_obj, "wall", meta.get(driver_obj, meta.ASSEMBLY), params)
        except Exception as ex:
            for i in new:
                doc.Objects.Delete(i, True)
            for o in deleted:
                doc.Objects.Undelete(o)
            return Swap(did, len(old), seconds=time.time() - t0, problem=str(ex) or type(ex).__name__)
    return Swap(did, len(old), len(new), time.time() - t0)


def _parts(doc, lib, driver_obj):
    """(params, ctx, Parts) of the wall's bricks, joints and weeps."""
    now = meta.params(driver_obj)
    ctx = kinds.get("wall").make_context(doc, lib, driver_obj, meta.get(driver_obj, meta.ASSEMBLY), now)
    bands = [b for b in ctx.bands if b.component == "masonry"]
    out = []
    for b in bands:
        for p in components.get(b.component).build(ctx, b):
            if is_brick(p.role):
                p.layer_name = p.layer_name or b.name
                out.append(p)
    return _params(now, bands), ctx, out
