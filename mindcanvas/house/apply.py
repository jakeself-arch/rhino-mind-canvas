"""Puts a house spec (spec.py) into a Rhino document: linetypes, layers, levels, dimension styles, named views.

    run(doc, lib, cfg, choices, restore=False)     -> Report

Running it again changes only what the list changed and what still reads the way this command left it (ledger.py).
In a file that already holds geometry the units and the annotation scaling stay as they are.

Undo: Rhino takes back layers, linetypes, dimension styles and objects itself. Document settings, document text,
named construction planes and named views are put back by _on_undo.
"""

import System
import Rhino

from .. import docutil, engine, enums, units
from . import LEDGER, LEVELS, SECTION, ledger, spec, views

D = Rhino.DocObjects
G = Rhino.Geometry
UNDO, UNDO_KEY = "House starter", "mindcanvas.house.undo"
BLACK = (0, 0, 0)
ON_SHEETS = "mc.dwg"            # sheets/store.py ID: on everything the drawing set makes


class Report(object):
    def __init__(self):
        self.did = {ledger.ADD: [], ledger.UPDATE: [], ledger.KEEP: [], ledger.YOURS: [], ledger.GONE: []}
        self.removed, self.problems, self.settings = [], [], []

    def __getitem__(self, step):
        return self.did[step]


# -- the document ------------------------------------------------------------------------------------------------
def is_empty(doc):
    """No objects (hidden and locked ones count) and no blocks, other than what the drawing set puts on the sheets."""
    s = D.ObjectEnumeratorSettings()
    s.HiddenObjects = s.LockedObjects = s.IncludeLights = True
    s.DeletedObjects = False
    if doc.Objects.ObjectCount(s) and any(not o.Attributes.GetUserString(ON_SHEETS) for o in doc.Objects.GetObjectList(s)):
        return False
    return doc.InstanceDefinitions.ActiveCount == 0 or all(b is None or b.IsDeleted or b.Name.startswith("MC ")
                                                           for b in doc.InstanceDefinitions)


def get_ledger(doc):
    return ledger.Ledger(doc.Strings.GetValue(SECTION, LEDGER))


def _put_text(doc, entry, value, section=SECTION):
    if value:
        doc.Strings.SetString(section, entry, value)
    elif doc.Strings.GetValue(section, entry):
        doc.Strings.Delete(section, entry)


# -- settings ------------------------------------------------------------------------------------------------------
SETTINGS = ("ModelAbsoluteTolerance", "ModelAngleToleranceDegrees", "ModelDistanceDisplayMode", "ModelDistanceDisplayPrecision",
            "ModelSpaceAnnotationScalingEnabled", "LayoutSpaceAnnotationScalingEnabled", "PageUnitSystem")
SHEET_TEXTS = ("hidden_in", "removed")          # sheets/store.py, section "mindcanvas.sheets": what it did to the model views
TEXTS = (LEVELS, LEDGER, "current.wall", "current.floor", "current.roof", "current.stair")


def snapshot(doc):
    """What Rhino's own undo doesn't bring back: settings, document text, the construction planes by name."""
    return {"units": doc.ModelUnitSystem, "settings": dict((k, getattr(doc, k)) for k in SETTINGS),
            "texts": dict((k, doc.Strings.GetValue(SECTION, k)) for k in TEXTS),
            "sheet_texts": dict((k, doc.Strings.GetValue("mindcanvas.sheets", k)) for k in SHEET_TEXTS),
            "cplanes": dict((c.Name, c.Plane) for c in doc.NamedConstructionPlanes),
            "dimension": doc.DimStyles.CurrentId}


def _record(doc, state):
    """An undo event that puts `state` back. Rhino only carries the state's number."""
    import scriptcontext
    held = scriptcontext.sticky.setdefault(UNDO_KEY, {})
    key = str(len(held) + 1)
    held[key] = state
    doc.AddCustomUndoEvent(UNDO, _on_undo, key)


def _on_undo(sender, e):
    try:
        import scriptcontext
        doc, old = e.Document, scriptcontext.sticky[UNDO_KEY][str(e.Tag)]
        now = snapshot(doc)
        # Rhino has undone the document text already: what it said comes from the state itself
        now["texts"], now["after"] = old.get("after") or now["texts"], old["texts"]
        _record(doc, now)
        put_back(doc, old, now["texts"][LEDGER])
    except Exception as ex:
        print("Mind Canvas house starter (undo): {}".format(ex))


def put_back(doc, old, made=None):
    """made: the ledger as it was until now."""
    now = ledger.Ledger(made) if made else get_ledger(doc)
    before = ledger.Ledger(old["texts"][LEDGER])
    drop = [n for n in views.in_ledger(now) if "view:" + n not in before.made and now.ours("view:" + n, views.read(doc, n))]
    if doc.ModelUnitSystem != old["units"]:
        doc.AdjustModelUnitSystem(old["units"], False)
    for k, v in old["settings"].items():
        if getattr(doc, k) != v:
            setattr(doc, k, v)
    for name in drop:
        doc.NamedViews.Delete(name)
    for key in now.made:
        name = key[7:]
        if key.startswith("cplane:") and name not in old["cplanes"] and doc.NamedConstructionPlanes.Find(name) >= 0:
            doc.NamedConstructionPlanes.Delete(name)
    for name, plane in old["cplanes"].items():
        doc.NamedConstructionPlanes.Add(name, plane)            # replaces one of the same name
    for k, v in old["texts"].items():
        _put_text(doc, k, v)
    for k, v in old["sheet_texts"].items():
        _put_text(doc, k, v, "mindcanvas.sheets")
    current = doc.DimStyles.Find(old["dimension"], True)
    if current is not None and not current.IsDeleted:
        doc.DimStyles.SetCurrent(current.Index, True)
    _later(doc, before)


def _later(doc, led):
    """Views can only be made from a viewport, which must not be touched in the middle of an undo: on Idle, make
    the ones the ledger holds and the file has lost (a Redo), or that read differently (an Undo of a change)."""
    todo = [led.made["view:" + n]["want"] for n in views.in_ledger(led) if not led.ours("view:" + n, views.read(doc, n))
            and views.read(doc, n) is None]
    if not todo:
        return
    serial = doc.RuntimeSerialNumber

    def on_idle(sender, e):
        Rhino.RhinoApp.Idle -= on_idle
        try:
            d = Rhino.RhinoDoc.FromRuntimeSerialNumber(serial)
            if d is not None:
                views.make(d, todo)
        except Exception as ex:
            print("Mind Canvas house starter (views after undo): {}".format(ex))
    Rhino.RhinoApp.Idle += on_idle


def _new_file(doc, s, rep):
    """Feet, shown as feet and inches, dimensions sized by the drawing scale. Only for a file with nothing in it."""
    unit = getattr(Rhino.UnitSystem, s.units["model"])
    if doc.ModelUnitSystem != unit:
        doc.AdjustModelUnitSystem(unit, False)
        engine.setup_document(doc)          # the tolerance is a length: 0.001" in the new unit
    doc.PageUnitSystem = Rhino.UnitSystem.Inches
    doc.ModelDistanceDisplayMode = Rhino.UI.DistanceDisplayMode.FeetInches
    doc.ModelDistanceDisplayPrecision = s.fraction
    doc.ModelSpaceAnnotationScalingEnabled = True
    doc.LayoutSpaceAnnotationScalingEnabled = True
    rep.settings.append("units")


# -- one sort of thing after the other: read(doc, name) -> dict or None, write(doc, wanted) ------------------------------
def _rgb(c):
    return [int(c.R), int(c.G), int(c.B)]


def read_linetype(doc, name):
    i = doc.Linetypes.Find(name)
    if i < 0:
        return None
    t = doc.Linetypes[i]
    return {"segments": int(t.SegmentCount), "length": round(float(t.PatternLength), 3)}


def write_linetype(doc, want):
    i = doc.Linetypes.Find(want["name"])
    t = D.Linetype() if i < 0 else doc.Linetypes[i]
    t.Name = want["name"]
    t.SetSegments(System.Array[System.Double](want["pattern"]))
    if i < 0:
        return doc.Linetypes.Add(t) >= 0
    return doc.Linetypes.Modify(t, i, True)


def read_layer(doc, path):
    i = doc.Layers.FindByFullPath(path, -1)
    if i < 0:
        return None
    l = doc.Layers[i]
    lt = doc.Linetypes[l.LinetypeIndex].Name if l.LinetypeIndex >= 0 else None
    return {"color": _rgb(l.Color), "print": round(float(l.PlotWeight), 3), "linetype": lt}


def write_layer(doc, want):
    i = docutil.ensure_layer(doc, want["path"], want["color"])
    l = doc.Layers[i]
    l.Color = docutil._color(want["color"])
    l.PlotColor = docutil._color(BLACK)
    l.PlotWeight = want["print"]
    if want["linetype"]:
        l.LinetypeIndex = max(doc.Linetypes.Find(want["linetype"]), -1)
    return doc.Layers.Modify(l, i, True)


def read_cplane(doc, name):
    i = doc.NamedConstructionPlanes.Find(name)
    if i < 0:
        return None
    p, s = doc.NamedConstructionPlanes[i].Plane, units.inch_scale(doc)
    return {"at": [round(v / s, 4) for v in (p.OriginX, p.OriginY, p.OriginZ)],
            "x": [round(v, 4) for v in (p.XAxis.X, p.XAxis.Y, p.XAxis.Z)], "z": [round(v, 4) for v in (p.ZAxis.X, p.ZAxis.Y, p.ZAxis.Z)]}


def write_cplane(doc, want):
    p = G.Plane(G.Point3d(0, 0, want["z"] * units.inch_scale(doc)), G.Vector3d(1, 0, 0), G.Vector3d(0, 1, 0))
    return doc.NamedConstructionPlanes.Add(want["name"], p) >= 0


def read_dimension(doc, name):
    d = doc.DimStyles.FindName(name)
    if d is None or d.IsDeleted:
        return None
    s = units.inch_scale(doc)
    return {"scale": round(float(d.DimensionScale), 3), "text": round(d.TextHeight / s, 4), "tick": round(d.ArrowLength / s, 4),
            "font": str(d.Font.QuartetName), "display": str(d.DimensionLengthDisplay), "resolution": int(d.LengthResolution),
            "gap": round(d.TextGap / s, 4), "arrow": str(d.ArrowType1)}


def write_dimension(doc, want):
    have = doc.DimStyles.FindName(want["name"])
    d = D.DimensionStyle() if have is None else have.Duplicate()
    s, T = units.inch_scale(doc), D.DimensionStyle
    d.Name = want["name"]
    if hasattr(d, "UnitSystem"):            # Rhino 8.36 and later: what the lengths below are measured in
        d.UnitSystem = doc.ModelUnitSystem
    d.Font = D.Font.FromQuartetProperties(want["font"], False, False) or D.Font(want["font"])     # None: not installed
    d.DimensionScale = want["scale"]
    d.TextHeight = want["text"] * s
    d.TextGap = want["gap"] * s
    d.ArrowType1 = d.ArrowType2 = T.ArrowType.Tick
    d.ArrowLength = want["tick"] * s
    d.LeaderArrowType = T.ArrowType.SolidTriangle
    d.LeaderArrowLength = want["arrow"] * s
    d.LeaderHasLanding = True
    d.LeaderLandingLength = want["arrow"] * s
    d.DimensionLineExtension = want["past_line"] * s
    d.ExtensionLineExtension = want["past_dimension"] * s
    d.ExtensionLineOffset = want["offset"] * s
    d.DimensionLengthDisplay = T.LengthDisplay.FeetAndInches
    d.LengthResolution = want["resolution"]
    d.ZeroSuppress = enums.none(T.ZeroSuppression)
    d.DimTextLocation = T.TextLocation.AboveDimLine
    d.ClearAllFieldOverrides()              # else the style is written to the file as an override and lost there
    if have is None:
        return doc.DimStyles.Add(d, False) >= 0
    return doc.DimStyles.Modify(d, have.Index, True)


def _each(doc, led, rep, restore, prefix, items, read, write):
    """items: [(name, wanted)]. One that fails is reported and the rest still gets made."""
    for name, want in items:
        key = prefix + name
        try:
            step = led.step(key, want, read(doc, name), restore)
            if step in (ledger.ADD, ledger.UPDATE):
                if not write(doc, want):
                    raise ValueError("Rhino did not take it")
                led.note(key, want, read(doc, name))
            rep[step].append(key)
        except Exception as ex:
            rep.problems.append("{} could not be made: {}".format(name, ex))


def _drop(doc, led, rep, prefix, wanted, read, delete):
    """Things of a story that is no longer there. The user's own changes to one keep it."""
    for name in led.leftovers(prefix, wanted):
        if led.ours(prefix + name, read(doc, name)):
            delete(name)
            rep.removed.append(prefix + name)
        led.forget(prefix + name)


def run(doc, lib, cfg, choices=None, restore=False, before=None):
    """choices: None keeps what this file chose earlier. before: a snapshot() taken before MCSetup ran."""
    led, rep = get_ledger(doc), Report()
    choices = dict(led.choices if choices is None else choices)
    s = spec.make(cfg, lib, choices)            # raises before anything is touched
    before = before or snapshot(doc)
    _record(doc, before)
    fresh = led.new and is_empty(doc)
    if fresh:
        _new_file(doc, s, rep)
    led.choices = choices

    _each(doc, led, rep, restore, "linetype:", [(n, {"name": n, "pattern": p}) for n, p in s.linetypes.items()],
          read_linetype, write_linetype)
    _each(doc, led, rep, restore, "layer:", [(l["path"], l) for l in s.layers], read_layer, write_layer)
    _drop(doc, led, rep, "cplane:", [l["name"] for l in s.levels], read_cplane, doc.NamedConstructionPlanes.Delete)
    _each(doc, led, rep, restore, "cplane:", [(l["name"], {"name": l["name"], "z": l["z"]}) for l in s.levels],
          read_cplane, write_cplane)
    _put_text(doc, LEVELS, spec.json.dumps(s.levels))
    _each(doc, led, rep, restore, "dimension:", [(d["name"], d) for d in s.dimensions], read_dimension, write_dimension)
    _drop(doc, led, rep, "view:", [v["name"] for v in s.views], views.read, doc.NamedViews.Delete)
    views.drop_cuts(doc, led, [v["name"] for v in s.views])
    with views.borrowed(doc) as vp:
        _each(doc, led, rep, restore, "view:", [(v["name"], v) for v in s.views], views.read,
              lambda d, want: views.make_one(d, vp, want))
    views.update_cuts(doc, led, s.views)

    _current_styles(doc, led, s)
    if fresh:
        d = doc.DimStyles.FindName(s.current_dimension)
        if d is not None:
            doc.DimStyles.SetCurrent(d.Index, True)
    _put_text(doc, LEDGER, led.text())
    before["after"] = dict((k, doc.Strings.GetValue(SECTION, k)) for k in TEXTS)
    rep.spec, rep.fresh = s, fresh
    return rep


def _current_styles(doc, led, s):
    """What the next wall, floor, roof and stair are made of. A style picked by hand stays; the truss picked in MCHouse
    becomes the next floor as long as the one before it is still the starter's."""
    from ..cmd import ui
    for kind, name in s.styles.items():
        key, have = "style:" + kind, doc.Strings.GetValue(ui.DOC_SECTION, "current." + kind) or None
        if led.step(key, name, {"name": have} if have else None) in (ledger.ADD, ledger.UPDATE):
            ui.set_current_assembly(kind, name, doc)
            led.note(key, name, {"name": name})


def scaling_off(doc):
    """True when this file's dimensions would come out tiny: the styles are at paper size."""
    return not doc.ModelSpaceAnnotationScalingEnabled       # the layout's may be off: a set of drawings needs it off


# -- the Rhino template -----------------------------------------------------------------------------------------------------
TEMPLATE = "Rhino Mind House.3dm"


def template_path():
    import os
    folder = Rhino.ApplicationSettings.FileSettings.TemplateFolder
    return os.path.join(folder, TEMPLATE) if folder and os.path.isdir(folder) else None


def save_template(doc, path):
    return doc.SaveAsTemplate(path)
