"""Build, rebuild and delete assemblies.

    create(doc, curve_obj, assembly_name, params)  turn a curve into a driver + build
    build(doc, driver_id)                          (re)generate a driver's parts
    delete_parts(doc, driver_id)
    rebuild_all(doc)
    update_params(doc, driver_obj, changes)        merge param changes + rebuild
    set_assembly(doc, driver_obj, assembly_name)
    add_opening(doc, host_obj, type_name, params, point)   window / door in a wall + rebuild
    update_opening(doc, opening_obj, changes, type_name)
    delete_openings(doc, host_id)

Openings are drivers of a HOSTED kind: build(opening) re-reads its line and builds the host.
Opening masses (mindcanvas/masses.py) write opening params; after every host build the masses
with one opening follow it (masses.follow). Wall masses (mindcanvas/wallmasses.py) write wall
drivers; a mass-driven wall's mass follows its base / height / moved line (wallmasses.follow), and
flip / reference / layer edits re-derive it from its mass (wallmasses.after_params).

Joins (mindcanvas/joins): an assembly's geometry depends on the drivers joined to it (walls at an
L / T, the floors and roofs over walls). build() rebuilds those partners afterwards - the ones
joined now and the ones joined at the last build (user text mc.joined) - so a move that breaks a
join cleans up the other side too. Partners are rebuilt without cascading further.
"""

import contextlib
import json
import time

import System
import Rhino

from . import docutil, grouping, kinds, library, meta, pathlines, selection, timing, units

UNASSIGNED = "Unassigned"
NO_ROOM = "It doesn't fit there, or it would overlap another window or door"
SECONDS = {}        # driver id -> how long its last build took (the UI's estimate for a batch)
BUILDS = {}         # driver id -> how many times its parts were replaced (safe.edit: what to put back)

# Detailed assemblies contain 1/32" membranes and 0.03" steel; anything
# coarser than this tolerance silently drops or distorts parts.
MAX_TOLERANCE_IN = 1.0 / 256.0
SETUP_TOLERANCE_IN = 0.001


def tolerance_ok(doc):
    return doc.ModelAbsoluteTolerance <= units.to_model(doc, MAX_TOLERANCE_IN) * 1.0001


def setup_document(doc):
    """Tighten tolerances for assembly-level detail. Units are left alone."""
    doc.ModelAbsoluteTolerance = units.to_model(doc, SETUP_TOLERANCE_IN)
    doc.ModelAngleToleranceDegrees = 0.1
    docutil.ensure_driver_layer(doc)


class BuildResult(object):
    def __init__(self, driver_id, part_ids, warnings, seconds, partners=None):
        self.driver_id = driver_id
        self.part_ids = part_ids
        self.warnings = warnings
        self.seconds = seconds
        self.partners = set(partners or ())   # ids joined now or at the previous build
        self.joined = []                      # BuildResults of the partners rebuilt with it
        self.skipped = []                     # ids of its windows / doors that could not be placed
        self.lost = []                        # the ones among them that were there before this build
        self.why = {}                         # what kept one of them out, when it isn't the room

    def __repr__(self):
        return "<BuildResult {} parts in {:.2f}s, {} warnings>".format(
            len(self.part_ids), self.seconds, len(self.warnings))


def _guid(x):
    return x if isinstance(x, System.Guid) else System.Guid(str(x))


_group_name = grouping.name


def create(doc, curve_obj, assembly_name, params=None, lib=None):
    lib = lib or library.get()
    assembly = lib.assembly(assembly_name)
    kind = assembly.get("kind", "wall")
    prm = dict(kinds.get(kind).DEFAULTS)
    prm.update(params or {})
    meta.write_driver(doc, curve_obj, kind, assembly_name, prm)
    obj = doc.Objects.FindId(curve_obj.Id)
    attrs = obj.Attributes.Duplicate()
    meta.remember_home(doc, attrs)
    attrs.LayerIndex = docutil.ensure_driver_layer(doc)
    doc.Objects.ModifyAttributes(obj, attrs, True)
    return build(doc, curve_obj.Id, lib)


def delete_parts(doc, driver_id):
    n = 0
    for obj in meta.parts_of(doc, driver_id):
        if doc.Objects.Delete(obj, True):
            n += 1
    return n


def _bake(doc, ctx, part, driver_id, group_index):
    attrs = Rhino.DocObjects.ObjectAttributes()
    attrs.LayerIndex = ctx.material_layer(part.material or UNASSIGNED)
    attrs.SetUserString(meta.KIND, meta.PART_KIND)
    attrs.SetUserString(meta.DRIVER, str(driver_id))
    attrs.SetUserString(meta.LAYER, part.layer_name or "")
    attrs.SetUserString(meta.ROLE, part.role or "")
    attrs.SetUserString(meta.MATERIAL, part.material or UNASSIGNED)
    for k, v in part.extra.items():
        attrs.SetUserString(meta.EXTRA_PREFIX + k, v if isinstance(v, str) else json.dumps(v))
    attrs.AddToGroup(grouping.group_of(doc, part, driver_id, group_index))
    if part.block is not None:
        return docutil.in_model(doc, doc.Objects.AddInstanceObject(part.block, part.xform, attrs))
    if isinstance(part.geometry, Rhino.Geometry.LinearDimension):      # a cabinet run's dimensions
        return docutil.in_model(doc, doc.Objects.AddLinearDimension(part.geometry, attrs))
    return docutil.in_model(doc, doc.Objects.Add(part.geometry, attrs))


def build(doc, driver_id, lib=None, sync=True, joined=True):
    """Regenerate a driver's parts. Parts are computed first, so a failure
    leaves the previous parts untouched. For an opening: re-read its line (sync)
    and build its host. joined: also rebuild the assemblies joined to it."""
    t0 = time.time()
    lib = lib or library.get()
    driver_id = _guid(driver_id)
    obj = doc.Objects.FindId(driver_id)
    if not meta.is_driver(obj):
        raise ValueError("Object {} is not a Mind Canvas driver".format(driver_id))
    kind = meta.get(obj, meta.TYPE, "wall")
    kmod = kinds.get(kind)
    if getattr(kmod, "HOSTED", False):
        host = kmod.host_of(doc, obj)
        if host is None:
            return BuildResult(driver_id, [], ["Opening has no host; delete it or run MCPurge."],
                               time.time() - t0)
        if sync:
            kmod.sync(doc, obj, host)
        return build(doc, host.Id, lib, joined=joined)
    ctx = kmod.make_context(doc, lib, obj, meta.get(obj, meta.ASSEMBLY), meta.params(obj))
    parts = kmod.build(ctx)

    # the new parts go in before the old ones go out, so a failure half way leaves the old wall whole
    was = meta.parts_of(doc, driver_id)
    old = [o.Id for o in was]
    gidx = docutil.ensure_group(doc, _group_name(kind, driver_id))
    ids = []
    with _quiet():      # live mode has nothing to do for a rebuild's own parts
        try:
            for p in parts:
                pid = _bake(doc, ctx, p, driver_id, gidx)
                if pid != System.Guid.Empty:
                    ids.append(pid)
                else:
                    ctx.warn("A '{}' part on layer '{}' could not be added.".format(p.role, p.layer_name))
        except Exception:
            for pid in ids:
                doc.Objects.Delete(pid, True)
            raise
        for oid in old:
            doc.Objects.Delete(oid, True)
    BUILDS[str(driver_id)] = BUILDS.get(str(driver_id), 0) + 1
    selection.touch_model()
    _place_opening_lines(doc, ctx)
    with _quiet():
        grouping.join_lines(doc, ctx)
    _follow_masses(doc, ctx)
    if kind == "wall":
        _follow_wall_mass(doc, ctx, driver_id)
    unseen = grouping.unseen(doc.Objects.FindId(driver_id))
    now = set(getattr(ctx, "join_partners", None) or ())
    now.discard(str(driver_id))
    partners = now | meta.joined_ids(obj)
    with _quiet():
        ops = getattr(ctx, "openings", None)
        meta.write_built(doc, doc.Objects.FindId(driver_id), now, grouping.records(doc, driver_id) if ops is not None else None,
                         gidx if unseen else None)
        if unseen:
            pathlines.hide(doc, [driver_id] + [op.id for op in ops or []])
        else:
            pathlines.show([driver_id])
    warnings = list(ctx.warnings) + list(lib.warnings)
    if not tolerance_ok(doc):
        warnings.insert(0, "Model tolerance is coarser than 1/256\"; thin layers may be "
                           "missing. Run MCSetup.")
    result = BuildResult(driver_id, ids, warnings, time.time() - t0, partners)
    result.skipped = list(getattr(ctx, "openings_skipped", None) or [])
    result.why = dict(getattr(ctx, "openings_why", None) or {})
    if result.skipped:
        had = set(o.Attributes.GetUserString(grouping.OPENING_TEXT) for o in was)
        result.lost = [i for i in result.skipped if i in had]
    SECONDS[str(driver_id)] = result.seconds
    timing.record("rebuild one " + kind, result.seconds, "{} parts".format(len(ids)))
    if joined:
        rebuild_partners(doc, [result], lib, skip={str(driver_id)})
    return result


def rebuild_partners(doc, results, lib=None, skip=()):
    """Rebuild (without cascading) the joined partners of the given build results that are not
    in `skip`; their results are appended to the first result's `joined`."""
    lib = lib or library.get()
    seen = set(skip) | set(str(r.driver_id) for r in results)
    todo = sorted(set(p for r in results for p in r.partners) - seen)
    out = []
    for pid in todo:
        try:
            o = doc.Objects.FindId(System.Guid(pid))
        except Exception:
            o = None
        if o is None or o.IsDeleted or not meta.is_driver(o) or hosted_kind(o):
            continue
        try:
            out.append(build(doc, o.Id, lib, joined=False))
        except Exception as ex:
            if results:
                results[0].warnings.append("A joined assembly could not be rebuilt: {}".format(ex))
    if results:
        results[0].joined.extend(out)
    return out


def _place_opening_lines(doc, ctx):
    """Move each opening's line to where its host put it (follows host curve edits)."""
    from . import live
    tol = doc.ModelAbsoluteTolerance
    with live.quiet():
        for op in getattr(ctx, "openings", None) or []:
            line = op.driver_line()
            cur = op.obj.Geometry
            if (isinstance(cur, Rhino.Geometry.Curve) and cur.PointAtStart.DistanceTo(line.PointAtStart) < tol
                    and cur.PointAtEnd.DistanceTo(line.PointAtEnd) < tol):
                continue
            doc.Objects.Replace(op.id, line)


def _follow_masses(doc, ctx):
    if not getattr(ctx, "openings", None):
        return
    from . import masses
    try:
        masses.follow(doc, ctx)
    except Exception as ex:
        ctx.warn("Opening masses could not follow their openings: {}".format(ex))


def _follow_wall_mass(doc, ctx, driver_id):
    from . import wallmasses
    try:
        wallmasses.follow(doc, ctx, doc.Objects.FindId(driver_id))
    except Exception as ex:
        ctx.warn("The wall mass could not follow its wall: {}".format(ex))


def hosted_kind(obj):
    return getattr(kinds.KINDS.get(meta.get(obj, meta.TYPE, "wall")), "HOSTED", False)


def rebuild_all(doc, kind=None, lib=None):
    lib = lib or library.get()
    with timing.span("rebuild all", kind or ""), _shared_joins(doc):
        out = [build(doc, d.Id, lib, joined=False) for d in meta.all_drivers(doc, kind) if not hosted_kind(d)]
        if kind is not None:
            out += rebuild_partners(doc, out, lib)
        return out


def _shared_joins(doc):
    """One analysis of the model's walls / floors / roofs for a whole batch of rebuilds (each build looks
    at every wall for its joins, so a batch would otherwise do it once per wall). Not while wall masses
    exist: their walls may be re-derived in the middle of a batch."""
    from . import wallmasses
    if wallmasses.all_wall_masses(doc):
        return contextlib.nullcontext()
    from .joins import find
    return find.session()


def build_many(doc, drivers, lib=None):
    """Build drivers (hosted ones through their host), each host once."""
    lib = lib or library.get()
    drivers = [d for d in drivers if d is not None]
    with timing.span("rebuild batch", "{} drivers".format(len(drivers))), _shared_joins(doc):
        return _build_many(doc, drivers, lib)


def _build_many(doc, drivers, lib):
    out, seen = [], set()
    for d in drivers:
        if hosted_kind(d):
            kmod = kinds.get(meta.get(d, meta.TYPE))
            host = kmod.host_of(doc, d)
            if host is None or str(host.Id) in seen:
                continue
            kmod.sync(doc, d, host)
            d = host
        if str(d.Id) in seen:
            continue
        seen.add(str(d.Id))
        out.append(build(doc, d.Id, lib, joined=False))
    return out + rebuild_partners(doc, out, lib)


# -- openings -----------------------------------------------------------------
def add_opening(doc, host_obj, type_name, params=None, point=None, lib=None):
    """Add a window / door to a host (point: where along it) and rebuild the host.
    Returns (opening object, BuildResult)."""
    from .openings import core
    lib = lib or library.get()
    with _quiet():
        op = core.create(doc, host_obj, type_name, params, point, lib)
    r = build(doc, host_obj.Id, lib)
    if r.lost or str(op.Id) in r.skipped:       # nothing would show of it, or another window would be gone
        with _quiet():
            doc.Objects.Delete(op, True)
        build(doc, host_obj.Id, lib)
        raise ValueError(r.why.get(str(op.Id)) or NO_ROOM)
    return doc.Objects.FindId(op.Id), r


def snap_to_coursing(doc, host_obj, type_name, params, lib=None):
    """Move a window (its sill; a door: its height) so its head + sealant joint lands on the
    nearest bed joint of the host's brick (exterior brick first, else any masonry layer).
    Returns (params, delta inches); delta 0.0 when the host has no brick or it already fits."""
    from .components import masonry
    from .openings import core
    lib = lib or library.get()
    if meta.get(host_obj, meta.TYPE) != "wall":
        return dict(params), 0.0
    kmod = kinds.get("wall")
    ctx = kmod.make_context(doc, lib, host_obj, meta.get(host_obj, meta.ASSEMBLY), meta.params(host_obj))
    bands = [b for b in ctx.bands if b.component == "masonry"]
    if not bands:
        return dict(params), 0.0
    ext = [b for b in bands if masonry.exposed_side(ctx, b) > 0]
    v = masonry.layout(ctx, max(ext or bands, key=lambda b: b.d_ext))
    if len(v.courses) < 2:
        return dict(params), 0.0
    t = core.merged_type(lib, type_name, params)
    sill = units.parse_length(params.get("sill", t["sill"]))
    height = units.parse_length(params.get("height", t["height"]))
    gap = units.parse_length(t["joint"] if ext else t["shim"])
    target = ctx.base_z + (sill + height + gap) * ctx.s
    best = min((c.z for c in v.courses[1:]), key=lambda z: abs(z - target))
    delta = (best - target) / ctx.s
    if abs(delta) < 1.0 / 64:
        return dict(params), 0.0
    out = dict(params)
    if t.get("category") == "door" or sill + delta < 0:
        out["height"] = round(height + delta, 4)
    else:
        out["sill"] = round(sill + delta, 4)
    return out, delta


def update_opening(doc, op_obj, changes=None, type_name=None, lib=None):
    from .openings import core
    with _quiet():
        if type_name:
            from . import masses
            core.set_type(doc, op_obj, type_name)
            op_obj = doc.Objects.FindId(op_obj.Id)
            masses.set_type(doc, op_obj, type_name)
        if changes:
            core.update(doc, op_obj, changes)
    r = build(doc, op_obj.Id, lib, sync=False)
    if r.lost:                                  # a window would be gone from the wall: safe.edit puts it back
        raise ValueError(next((r.why[i] for i in r.lost if i in r.why), NO_ROOM))
    return r


def delete_openings(doc, host_id):
    """Delete a host's openings, and their masses when no other wall uses them."""
    from . import masses
    from .openings import core
    n = 0
    mass_ids = []
    with _quiet():
        for o in core.hosted(doc, host_id):
            mid = meta.get(o, masses.MASS)
            if doc.Objects.Delete(o, True):
                n += 1
                if mid:
                    mass_ids.append(mid)
    if mass_ids:
        masses.delete_unused(doc, mass_ids)
    return n


def home_layer(doc, obj):
    """Where a released curve / solid goes: the layer it was on before Mind Canvas took it, else the
    current layer, else Default; never a Mind Canvas layer or an assembly layer (laylink would turn
    it back into an assembly)."""
    from . import laylink

    def ok(idx):
        if idx is None or idx < 0 or idx >= doc.Layers.Count:
            return False
        layer = doc.Layers[idx]
        path = layer.FullPath or ""
        return (not layer.IsDeleted and path.split("::")[0] not in (docutil.ROOT_LAYER, laylink.ROOT)
                and laylink.assembly_of_layer(doc, idx) is None)

    home = meta.get(obj, meta.HOME)
    if home:
        try:
            layer = doc.Layers.FindId(System.Guid(home))
        except Exception:
            layer = None
        if layer is not None and ok(layer.Index):
            return layer.Index
    if ok(doc.Layers.CurrentLayerIndex):
        return doc.Layers.CurrentLayerIndex
    return docutil.ensure_layer(doc, "Default")


def release(doc, driver_id, lib=None):
    """An assembly whose parts were all deleted while its line stayed. When nobody sees that line (grouping.unseen) it is gone
    too. A line that shows (cabinets, a curved floor) stays: it loses its Mind Canvas user text, drives nothing and goes back to
    its layer (home_layer). A wall driven by a wall mass gives back the SOLID (the neighbors re-derive). A
    wall's windows / doors are deleted. The assemblies joined to it rebuild. Returns
    (kept object or None, BuildResults)."""
    from . import wallmasses
    lib = lib or library.get()
    obj = doc.Objects.FindId(_guid(driver_id))
    if not meta.is_driver(obj) or hosted_kind(obj):
        return None, []
    kind = meta.get(obj, meta.TYPE, "wall")
    partners = meta.joined_ids(obj)
    delete_openings(doc, obj.Id)
    with _quiet():
        delete_parts(doc, obj.Id)               # its windows' parts: a click on the wall doesn't take those
    out = []
    mass = wallmasses.mass_of(doc, obj)
    with _quiet():
        if mass is not None:
            doc.Objects.Delete(obj, True)
            out.extend(wallmasses.release(doc, obj.Id, lib, keep=True))
            kept = doc.Objects.FindId(mass.Id)
        elif grouping.unseen(obj):
            doc.Objects.Delete(obj, True)
            kept = None
        else:
            kept = meta.strip(doc, obj, home_layer(doc, obj))
    done = set(str(r.driver_id) for r in out)
    for pid in sorted(partners - done):
        try:
            o = doc.Objects.FindId(System.Guid(pid))
        except Exception:
            o = None
        if o is None or o.IsDeleted or not meta.is_driver(o) or hosted_kind(o):
            continue
        try:
            out.append(build(doc, o.Id, lib))
        except Exception as ex:
            print("Mind Canvas: a joined assembly could not be rebuilt: {}".format(ex))
    return kept, out


def orphan_openings(doc):
    from .openings import core
    return [o for o in meta.all_drivers(doc, core.KIND) if core.host_of(doc, o) is None]


def _quiet():
    from . import live
    return live.quiet()


def update_params(doc, driver_obj, changes, lib=None):
    own = getattr(kinds.get(meta.get(driver_obj, meta.TYPE, "wall")), "update_params", None)
    if own is not None:             # a kind that checks and applies its changes itself (cabinets)
        return own(doc, driver_obj, changes, lib)
    prm = meta.params(driver_obj)
    for k, v in changes.items():
        if v is None:
            prm.pop(k, None)
        else:
            prm[k] = v
    return _become(doc, driver_obj, meta.get(driver_obj, meta.TYPE), meta.get(driver_obj, meta.ASSEMBLY), prm, lib)


def _become(doc, driver_obj, kind, assembly_name, params, lib, force=False):
    """Give a driver these settings and rebuild it. When that fails its old settings go back, and its old parts too if they
    were replaced already."""
    did = driver_obj.Id
    was = (meta.get(driver_obj, meta.TYPE), meta.get(driver_obj, meta.ASSEMBLY), meta.params(driver_obj))
    builds = BUILDS.get(str(did))
    meta.write_driver(doc, driver_obj, kind, assembly_name, params)
    try:
        r = build(doc, did, lib)
        return _after_wall_params(doc, driver_obj, was[2], params, lib, force) or r
    except Exception:
        d = doc.Objects.FindId(did)
        if d is not None and not d.IsDeleted:
            meta.write_driver(doc, d, *was)
            if BUILDS.get(str(did)) != builds:
                try:
                    build(doc, did, lib)
                except Exception as ex:
                    print("Mind Canvas: the {} could not be put back ({}); use Undo.".format(str(was[0]).replace("_", " "), ex))
        raise


def _after_wall_params(doc, driver_obj, old, new, lib, force=False):
    """A mass-driven wall: flip / reference / thickness changes re-derive it from its mass."""
    if meta.get(driver_obj, meta.TYPE) != "wall":
        return None
    from . import wallmasses
    return wallmasses.after_params(doc, driver_obj.Id, old, new, lib, force)


def set_override(doc, driver_obj, layer_name, key, value, lib=None):
    prm = meta.params(driver_obj)
    ov = prm.setdefault("overrides", {}).setdefault(layer_name, {})
    if value is None:
        ov.pop(key, None)
    else:
        ov[key] = value
    return update_params(doc, driver_obj, {"overrides": prm["overrides"]}, lib)


def set_layers(doc, driver_obj, layers, lib=None):
    """Give one wall its own layer stack (None = back to the assembly's)."""
    return update_params(doc, driver_obj, {"layers": layers or None}, lib)


def set_assembly(doc, driver_obj, assembly_name, lib=None):
    lib = lib or library.get()
    kind = lib.assembly(assembly_name).get("kind", "wall")
    prm = meta.params(driver_obj)
    prm.pop("layers", None)  # a per-wall stack belonged to the old assembly
    return _become(doc, driver_obj, kind, assembly_name, prm, lib, force=True)


def orphan_parts(doc):
    found = doc.Objects.FindByUserString(meta.KIND, meta.PART_KIND, True) or []
    out = []
    for o in found:
        did = meta.get(o, meta.DRIVER)
        d = doc.Objects.FindId(System.Guid(did)) if did else None
        if d is None or d.IsDeleted:
            out.append(o)
    return out


def rebuild_as(doc, driver_obj, assembly_name, params, lib=None):
    """Give a driver an assembly and a whole set of params in one rebuild (MCMatch)."""
    lib = lib or library.get()
    kind = lib.assembly(assembly_name).get("kind", "wall")
    return _become(doc, driver_obj, kind, assembly_name, params, lib, force=True)
