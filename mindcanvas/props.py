"""Properties: what the inspector (MCInspector, eto/inspector.py) shows and changes for each kind
of assembly.

FIELDS[kind] lists the settings a kind shows: key, label, type (assembly | length | number |
choice | bool) and the choices of a choice. Kinds without an entry show the assembly and detail
level only; ACTIONS[kind] are the buttons that run the full edit commands.

    selected(doc)                     the selected assemblies: drivers, and windows / doors for
                                      their parts (a wall mass selects its wall)
    value(lib, driver, field)         the current value (lengths in inches)
    apply(doc, lib, drivers, field, value, snap)   change it on every driver, rebuild them
"""

from . import engine, masses, meta, safe, timing, units
from .curtainwall import settings as cwsettings
from .kinds import floor as floorkind
from .kinds import stair as stairkind
from .kinds import wall as wallkind
from .openings import core as opcore
from .roofs import shape as rshape
from .cabinets import catalog as cabcat
from .cabinets import edit as cabedit
from .cabinets import layout as cablayout

LODS = ("schematic", "design", "detail")
KIND_NAMES = {"wall": ("wall", "walls"), "curtain_wall": ("curtain wall", "curtain walls"),
              "floor": ("floor", "floors"), "roof": ("roof", "roofs"),
              "opening": ("window / door", "windows / doors"), "stair": ("stair", "stairs"),
              "cabinet": ("run of cabinets", "runs of cabinets")}
DEFAULT_REFERENCE = {"wall": "center", "curtain_wall": "glass", "floor": "framing_bottom"}
SNAP_KEYS = ("assembly", "width", "height", "sill", "head")   # opening changes that move the head


class Field(object):
    """type: assembly | length | number | choice | bool | text. A setting that isn't one plain value of the driver
    brings its own get(lib, driver) -> value and put(lib, driver, new) -> the changes to its params."""

    def __init__(self, key, label, type_, choices=None, doors_only=False, get=None, put=None, check=None):
        self.key, self.label, self.type = key, label, type_
        self.choices = tuple(choices or ())
        self.doors_only = doors_only
        self.get, self.put, self.check = get, put, check

    def __repr__(self):
        return "Field({})".format(self.key)


def _assembly(label="Assembly"):
    return Field("assembly", label, "assembly")


def _lod():
    return Field("lod", "Detail level", "choice", LODS)


FIELDS = {
    "wall": [_assembly(), Field("height", "Height", "length"), Field("base_offset", "Base offset", "length"),
             Field("reference", "Location line", "choice", wallkind.REFERENCES),
             Field("flip", "Flip side", "bool"), _lod()],
    "curtain_wall": [_assembly(), Field("height", "Height", "length"),
                     Field("base_offset", "Base offset", "length"),
                     Field("reference", "Location line", "choice", cwsettings.REFERENCES),
                     Field("style", "Joints", "choice", cwsettings.STYLES),
                     Field("spacing", "Grid spacing", "length"),
                     Field("flip", "Flip side", "bool"), _lod()],
    "floor": [_assembly(), Field("base_offset", "Elevation", "length"),
              Field("reference", "Elevation is at", "choice", floorkind.REFERENCES), _lod()],
    "roof": [_assembly(), Field("base_offset", "Plate height", "length"),
             Field("shape", "Shape", "choice", rshape.SHAPES), Field("pitch", "Pitch (x in 12)", "number"),
             Field("overhang", "Overhang", "length"), Field("rake", "Rake", "length"),
             Field("flip", "Flip (shed)", "bool"), _lod()],
    "opening": [_assembly("Type"), Field("width", "Width", "length"), Field("height", "Height", "length"),
                Field("sill", "Sill", "length"),
                Field("swing", "Swing", "choice", ("in", "out"), doors_only=True),
                Field("hinge", "Hinge", "choice", ("left", "right"), doors_only=True),
                Field("head", "Head course", "choice", ("none", "soldier", "sailor"))],
    "stair": [_assembly(), Field("height", "Floor to floor", "length"),
              Field("floors", "Floors climbed", "number"), Field("width", "Width", "length"),
              Field("base_offset", "Elevation", "length"),
              Field("side", "Curve on the stair's", "choice", stairkind.SIDES),
              Field("flip", "Up the other way", "bool"),
              Field("laps", "Laps (closed curve)", "number"),
              Field("style", "Built as", "choice", stairkind.STYLES),
              Field("max_riser", "Max riser", "length")],
    "cabinet": [_assembly("Style"), Field("run", "Run", "choice", cabcat.RUN_NAMES),
                Field("length", "Length", "length"),
                Field("max_width", "Widest cabinet", "length"), Field("count", "Equal cabinets (0 = auto)", "number"),
                Field("base_height", "Base height", "length"), Field("base_depth", "Base depth", "length"),
                Field("base_fill", "Base cabinets are", "choice", [t.key for t in cabcat.fills(cabcat.BASE)]),
                Field("uppers", "Wall cabinets", "bool"),
                Field("upper_fill", "Wall cabinets are", "choice", [t.key for t in cabcat.fills(cabcat.UPPER)]),
                Field("shelf_count", "Open shelves (0 = auto)", "number"),
                Field("upper_bottom", "Wall cabinets start at", "length"),
                Field("upper_height", "Wall cabinet height", "length"), Field("upper_depth", "Wall cabinet depth", "length"),
                Field("align_uppers", "Line up with the base", "bool"),
                Field("tall_height", "Tall cabinet height", "length"),
                Field("corner", "Inside corners", "choice", cabcat.CORNERS),
                Field("left_end", "Left end", "choice", cabcat.ENDS), Field("right_end", "Right end", "choice", cabcat.ENDS),
                Field("side", "Side of the line", "choice", cabcat.SIDES),
                Field("dims", "Dimensions", "choice", cabcat.DIMS), _lod()],
}
GENERIC = [_assembly(), _lod()]

ACTIONS = {
    "wall": [("Layers...", "MCLayers"), ("Framing...", "MCFraming"), ("Joins...", "MCJoin"),
             ("Split by height...", "MCZones"), ("Trim...", "MCTrim"), ("Add window / door", "MCOpening"), ("Section cut", "MCSectionCut")],
    "curtain_wall": [("Grid editor...", "MCCurtainGrid"), ("All settings...", "MCEditCurtainWall"),
                     ("Add door", "MCOpening"), ("Section cut", "MCSectionCut")],
    "floor": [("Span, spacing, framing...", "MCEditFloor"), ("Section cut", "MCSectionCut")],
    "roof": [("Ridge, framing...", "MCEditRoof"), ("Section cut", "MCSectionCut")],
    "opening": [("Snap / remove...", "MCEditOpening")],
    "stair": [("Stair settings...", "MCEditStair"), ("Section cut", "MCSectionCut")],
    "cabinet": [("Cabinets...", "MCCabinets"), ("Place / change", "MCCabinetPiece"), ("Style...", "MCCabinetStyle"),
                ("Section cut", "MCSectionCut")],
}


def fields(kind):
    return FIELDS.get(kind, GENERIC)


def kind_name(kind, n=1):
    one, many = KIND_NAMES.get(kind, (kind, kind + "s"))
    return one if n == 1 else many


def kind_label(kind, n):
    return "{} {}".format(n, kind_name(kind, n))


def label(value):
    """'exterior_face' -> 'Exterior face'."""
    s = str(value).replace("_", " ")
    return s[:1].upper() + s[1:]


def assembly_of(doc, obj):
    """The assembly an object stands for: a window / door for its line and parts, else the driver
    (a part selects its assembly, a wall mass its wall); None for anything else."""
    from . import wallmasses
    d = opcore.opening_of(doc, obj) or meta.driver_of(doc, obj)
    if d is None and wallmasses.is_wall_mass(obj):
        d = wallmasses.wall_of(doc, obj)
    return d


def selected(doc):
    """Assemblies of the selected objects (assembly_of), in selection order."""
    from . import selection
    return selection.drivers(doc)


def by_kind(drivers):
    """[(kind, [drivers])] in the order the kinds were first selected."""
    groups = []
    for d in drivers:
        k = meta.get(d, meta.TYPE)
        for kk, ds in groups:
            if kk == k:
                ds.append(d)
                break
        else:
            groups.append((k, [d]))
    return groups


def is_door(lib, driver):
    try:
        return opcore.merged_type(lib, meta.get(driver, meta.ASSEMBLY)).get("category") == "door"
    except Exception:
        return False


def settings(lib, driver):
    """Every setting of a driver, merged over its assembly / type defaults."""
    kind = meta.get(driver, meta.TYPE)
    prm = meta.params(driver)
    name = meta.get(driver, meta.ASSEMBLY)
    if kind == "opening":
        t = opcore.merged_type(lib, name, prm)
        s = dict(t)
        s.update(prm)
        s.setdefault("head", t.get("masonry", {}).get("head", "none"))
        return s
    asm = lib.assembly(name)
    if kind == "curtain_wall":
        s = dict(cwsettings.merged(asm, prm))
    elif kind == "roof":
        s = dict(rshape.merged(asm, prm))
    elif kind == "stair":
        s = dict(stairkind.DEFAULTS, floors=1, laps=1)
        s.update(stairkind.settings(asm, prm))
        s.update(prm)
    elif kind == "cabinet":
        s = dict(cablayout.settings(prm), length=cabedit.run_length(driver, driver.Document))
    else:
        s = dict(prm)
    for k, v in prm.items():
        s.setdefault(k, v)
    if kind == "wall" and asm.get("zones"):
        s.setdefault("zones", asm["zones"])
    s.setdefault("height", asm.get("default_height", 120))
    s.setdefault("base_offset", 0)
    s.setdefault("reference", asm.get("default_reference", DEFAULT_REFERENCE.get(kind, "center")))
    s.setdefault("flip", False)
    s.setdefault("lod", "detail")
    return s


def coerce(field, raw):
    """A stored setting as the field's type (None when it cannot be read)."""
    try:
        if field.type == "length":
            return round(units.parse_length(raw), 4)
        if field.type == "number":
            return round(float(raw), 4)
        if field.type == "bool":
            return bool(raw)
        return None if raw is None else str(raw)
    except (TypeError, ValueError):
        return None


def value(lib, driver, field):
    if field.type == "assembly":
        return meta.get(driver, meta.ASSEMBLY)
    if field.get is not None:
        return field.get(lib, driver)
    try:
        s = settings(lib, driver)
    except Exception:
        return None
    return coerce(field, s.get(field.key))


def common(lib, drivers, field):
    """(value, mixed): the value shared by every driver, or (first value, True)."""
    vals = [value(lib, d, field) for d in drivers]
    first = vals[0] if vals else None
    return first, any(v != first for v in vals[1:])


def watched(doc, drivers):
    """What an edit of these can change: them, and the walls their windows / doors sit in."""
    ids = [d.Id for d in drivers]
    for d in drivers:
        if meta.get(d, meta.TYPE) == "opening":
            h = opcore.host_of(doc, d)
            if h is not None:
                ids.append(h.Id)
    return ids


def apply(doc, lib, drivers, field, new, snap=True):
    """Set one field on every driver (skipping those that already have it); returns BuildResults. One undo
    step; when one of them cannot be built they all stay as they were (safe.EditFailed)."""
    todo = [d for d in drivers if value(lib, d, field) != new]
    if not todo:
        return []
    with safe.edit(doc, "Mind Canvas: " + field.label, watched(doc, todo), lib), \
            timing.span("panel edit", "{}, {}".format(field.label, kind_label(meta.get(todo[0], meta.TYPE), len(todo)))):
        if meta.get(todo[0], meta.TYPE) == "opening":
            return _apply_openings(doc, lib, todo, field, new, snap)
        if len(todo) > 1 and _batches(doc, todo):
            return _apply_batch(doc, lib, todo, field, new)
        out = []
        for d in todo:
            d = doc.Objects.FindId(d.Id)
            if d is None or d.IsDeleted:
                continue
            if field.type == "assembly":
                out.append(engine.set_assembly(doc, d, new, lib))
            else:
                out.append(engine.update_params(doc, d, _changes(lib, d, field, new), lib))
        return out


def _batches(doc, drivers):
    """Walls driven by a wall mass are re-derived one by one, kinds that apply their own changes too; everything
    else rebuilds as one batch."""
    from . import kinds, wallmasses
    mods = [kinds.get(meta.get(d, meta.TYPE)) for d in drivers]
    if any(getattr(m, "update_params", None) and not getattr(m, "BATCHES", False) for m in mods):
        return False
    return not any(meta.get(d, meta.TYPE) == "wall" and wallmasses.mass_of(doc, d) is not None for d in drivers)


def _apply_batch(doc, lib, todo, field, new):
    with engine._quiet():
        for d in todo:
            d = doc.Objects.FindId(d.Id)
            kind, name, prm = meta.get(d, meta.TYPE), meta.get(d, meta.ASSEMBLY), meta.params(d)
            if field.type == "assembly":
                name = new
                kind = lib.assembly(new).get("kind", kind)
                prm.pop("layers", None)
            else:
                for k, v in _changes(lib, d, field, new).items():
                    if v is None:
                        prm.pop(k, None)
                    else:
                        prm[k] = v
            meta.write_driver(doc, d, kind, name, prm)
    return engine.build_many(doc, [doc.Objects.FindId(d.Id) for d in todo], lib)


def _changes(lib, driver, field, new):
    return field.put(lib, driver, new) if field.put is not None else companions(lib, driver, field.key, new)


def companions(lib, driver, key, new):
    """The change plus what it needs to build: a flat roof turned into a shed / gable gets a
    6 in 12 pitch when it has none; a stair going up the other way swaps its side too, so it stays
    where it is (as MCEditStair's Flip); another kind of cabinet run brings its own sizes."""
    changes = {key: new}
    if meta.get(driver, meta.TYPE) == "cabinet" and key == "run":
        changes.update(cabedit.preset_changes())
    if meta.get(driver, meta.TYPE) == "stair" and key == "flip":
        changes["side"] = stairkind.turned(settings(lib, driver))["side"]
    if meta.get(driver, meta.TYPE) == "roof" and key == "shape" and new != "flat":
        try:
            pitch = float(settings(lib, driver).get("pitch") or 0)
        except (TypeError, ValueError):
            pitch = 0.0
        if pitch <= 0:
            changes["pitch"] = 6.0
    return changes


def _apply_openings(doc, lib, ops, field, new, snap):
    hosts = {}
    with engine._quiet():
        for o in ops:
            o = doc.Objects.FindId(o.Id)
            if o is None or o.IsDeleted:
                continue
            changes = {}
            if field.type == "assembly":
                opcore.set_type(doc, o, new)
                o = doc.Objects.FindId(o.Id)
                masses.set_type(doc, o, new)
            else:
                changes[field.key] = new
            h = opcore.host_of(doc, o)
            if snap and h is not None and field.key in SNAP_KEYS:
                s = settings(lib, o)
                full = dict((k, units.parse_length(s[k])) for k in ("width", "height", "sill"))
                full.update(changes)
                out, delta = engine.snap_to_coursing(doc, h, meta.get(o, meta.ASSEMBLY), full, lib)
                if delta:
                    for k in ("height", "sill"):
                        if out.get(k) != full.get(k):
                            changes[k] = out[k]
            if changes:
                opcore.update(doc, o, changes)
            if h is not None:
                hosts[str(h.Id)] = h
    return [engine.build(doc, h.Id, lib) for h in hosts.values()]
