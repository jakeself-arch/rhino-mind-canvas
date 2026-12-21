"""Change the bricks of walls that are already in the model, light <-> separate, and nothing else of them.

    swap(doc, lib, driver_obj, build="light") -> Swap
    walls(doc, build)                            the wall drivers it would change

The new bricks, joints and ties are worked out and added first. Only when every one of them is in the model
do the old ones go; when anything fails on the way the wall keeps the bricks it had. Studs, windows, lintels
and flashing are not touched. The caller owns the undo record (cmd/lightbrick.py: one for all walls).
"""

import time

import System
import Rhino

from . import components, docutil, engine, kinds, library, live, meta
from .components import brickmesh
from .components.base import LayerBand

EXTRAS = ("brick_ties",)          # assembly extras that hold ties


class Swap(object):
    def __init__(self, driver_id, before=0, after=0, seconds=0.0, problem=None):
        self.driver_id, self.before, self.after = driver_id, before, after
        self.seconds, self.problem = seconds, problem

    @property
    def changed(self):
        return self.problem is None and self.after > 0


def is_brick(role):
    return bool(role) and (role.startswith(("brick", "mortar")) or role == "weep")


def _is_block(o):
    return isinstance(o, Rhino.DocObjects.InstanceObject)


def old_parts(doc, driver_id):
    return [o for o in meta.parts_of(doc, driver_id) if is_brick(meta.get(o, meta.ROLE))]


def _is_light(parts):
    return not any(_is_block(o) for o in parts)


def walls(doc, build="light"):
    out = []
    for d in meta.all_drivers(doc, "wall"):
        ps = old_parts(doc, d.Id)
        if ps and _is_light(ps) != (build == "light"):
            out.append(d)
    return out


def _params(params, bands, build):
    """The wall's params with its brick layers set to `build` (an override only where it is needed)."""
    ov = dict((k, dict(v)) for k, v in (params.get("overrides") or {}).items())
    for b in bands:
        own = ov.setdefault(b.name, {})
        own.pop("build", None)
        if brickmesh.wanted(b.spec.get("options") or {}) != (build == "light"):
            own["build"] = build
        if not own:
            del ov[b.name]
    out = dict(params)
    if ov:
        out["overrides"] = ov
    else:
        out.pop("overrides", None)
    return out


def swap(doc, lib, driver_obj, build="light"):
    t0 = time.time()
    lib = lib or library.get()
    did = driver_obj.Id
    old = old_parts(doc, did)
    if not old:
        return Swap(did, problem="this wall has no bricks")
    if _is_light(old) == (build == "light"):
        return Swap(did, len(old), problem="its bricks are {} already".format(build))
    new = []
    deleted = []
    with live.quiet():
        try:
            params, ctx, parts = _parts(doc, lib, driver_obj, build)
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


def _parts(doc, lib, driver_obj, build):
    """(params, ctx, Parts) of the wall's bricks, joints, weeps and ties."""
    name, now = meta.get(driver_obj, meta.ASSEMBLY), meta.params(driver_obj)
    kind = kinds.get("wall")
    ctx = kind.make_context(doc, lib, driver_obj, name, now)
    params = _params(now, [b for b in ctx.bands if b.component == "masonry"], build)
    ctx = kind.make_context(doc, lib, driver_obj, name, params)
    bands = [b for b in ctx.bands if b.component == "masonry"]
    for i, spec in enumerate(ctx.assembly.get("extras", []) + (params.get("extras") or [])):
        if spec.get("component") in EXTRAS:
            bands.append(LayerBand(-1 - i, spec, 0.0, 0.0))
    out = []
    for b in bands:
        for p in components.get(b.component).build(ctx, b):
            if is_brick(p.role):
                p.layer_name = p.layer_name or b.name
                out.append(p)
    if build == "light" and any(p.block is not None for p in out):
        raise ValueError("; ".join(w for w in ctx.warnings if "light" in w) or "the light bricks could not be made")
    return params, ctx, out
