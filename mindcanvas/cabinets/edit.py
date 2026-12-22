"""Changes to runs of cabinets and their styles in the model.

Every change of a run goes through commit(): the new run is worked out first, so a value that cannot
be built never touches the model, and if building still fails the run is put back as it was. The
callers wrap a change in one undo record (undo())."""

import contextlib
import copy
import json
import os

import Rhino

from .. import engine, live, meta, units
from . import layout
from . import style as cabstyle

G = Rhino.Geometry
KIND = "cabinet"
# what a preset (kitchen, vanity, ...) decides: dropped when a run becomes another preset
PRESET_KEYS = ("base_height", "base_depth", "base_fill", "upper_bottom", "upper_height", "upper_depth", "shelf_count", "upper_fill", "uppers", "base",
               "back", "counter_back", "max_width", "counter", "align_uppers", "left_end", "right_end")


@contextlib.contextmanager
def undo(doc, label):
    """One undo step (inside a command its own record is already open and holds it)."""
    n = doc.BeginUndoRecord("Mind Canvas: " + label)
    try:
        yield
    finally:
        if n:
            doc.EndUndoRecord(n)


def context(doc, lib, driver, params=None, name=None):
    from ..kinds import cabinet
    return cabinet.make_context(doc, lib, driver, name or meta.get(driver, meta.ASSEMBLY),
                                meta.params(driver) if params is None else params)


def runs(doc, name=None):
    """Runs of cabinets (of one style)."""
    return [d for d in meta.all_drivers(doc, KIND) if not d.IsDeleted and (name is None or meta.get(d, meta.ASSEMBLY) == name)]


def commit(doc, lib, driver, params, name=None, curve=None):
    """Give a run new params (and style, and line). Raises with a message and leaves it as it was
    when the result cannot be built. Returns the BuildResult."""
    did = driver.Id
    driver = doc.Objects.FindId(did)
    old_name, old = meta.get(driver, meta.ASSEMBLY), meta.params(driver)
    old_curve = driver.Geometry.DuplicateCurve() if curve is not None else None
    with live.quiet():
        if curve is None:
            context(doc, lib, driver, params, name)            # raises before anything changes
        elif not doc.Objects.Replace(did, curve):
            raise layout.LayoutError("The run's line could not be changed (is it locked?).")
        try:
            if curve is not None:
                context(doc, lib, doc.Objects.FindId(did), params, name)
            meta.write_driver(doc, doc.Objects.FindId(did), KIND, name or old_name, params)
            return engine.build(doc, did, lib)
        except Exception:
            if curve is not None:
                doc.Objects.Replace(did, old_curve)
            meta.write_driver(doc, doc.Objects.FindId(did), KIND, old_name, old)
            try:
                engine.build(doc, did, lib)
            except Exception as ex:
                print("Mind Canvas: the cabinets could not be put back ({}); use Undo.".format(ex))
            raise


def preset_changes():
    """What to clear when a run becomes another preset, so it takes that preset's sizes."""
    return dict((k, None) for k in PRESET_KEYS)


def change(doc, lib, driver, changes):
    """Set some params (None = back to the run's default). "length" is the line's own length."""
    driver = doc.Objects.FindId(driver.Id)
    prm, curve = meta.params(driver), None
    for k, v in changes.items():
        if k == "length":
            if v is not None:
                n = layout.length(v, "Run length", 6, 12000)
                if abs(n - run_length(driver, doc)) > 1e-4:
                    curve = with_length(driver.Geometry, n * units.inch_scale(doc))
        elif v is None:
            prm.pop(k, None)
        else:
            prm[k] = v
    return commit(doc, lib, driver, prm, curve=curve)


def run_length(driver, doc=None):
    doc = doc or driver.Document or Rhino.RhinoDoc.ActiveDoc
    return units.to_inches(doc, driver.Geometry.GetLength())


def with_length(curve, length):
    """The line with a new length (model units): its end point as drawn moves along the last part."""
    ok, pl = curve.TryGetPolyline()
    pts = [G.Point3d(p) for p in pl] if ok else [curve.PointAtStart, curve.PointAtEnd]
    before = sum(a.DistanceTo(b) for a, b in zip(pts[:-1], pts[1:-1]))
    last = length - before
    if last <= 0:
        raise layout.LayoutError("The run turns a corner; its first parts are already longer than that.")
    d = pts[-1] - pts[-2]
    d.Unitize()
    pts[-1] = pts[-2] + d * last
    return G.PolylineCurve(pts) if len(pts) > 2 else G.LineCurve(pts[0], pts[1])


# -- styles ---------------------------------------------------------------------------------------
def _model_styles():
    """The styles module of the new UI (styles edited in the model), or None without it."""
    try:
        from .. import styles
        return styles
    except ImportError:
        return None


def style_names(lib):
    return lib.assemblies(KIND)


def is_detached(driver):
    return cabstyle.is_detached(meta.get(driver, meta.ASSEMBLY), meta.params(driver))


def style_of(lib, driver):
    """The look a run has now (cabinets/style.py keys)."""
    name = meta.get(driver, meta.ASSEMBLY)
    return cabstyle.effective(name, lib.assembly(name), meta.params(driver))


def set_style(doc, lib, drivers, name):
    """Give runs a style (an attached one, also when they were detached). All or none."""
    lib.assembly(name)
    done, out = [], []
    for d in drivers:
        prm = meta.params(d)
        before = (d, meta.get(d, meta.ASSEMBLY), copy.deepcopy(prm))
        prm.pop(cabstyle.OWN, None)
        try:
            out.append(commit(doc, lib, d, prm, name))
        except Exception:
            for b, n, p in done:
                commit(doc, lib, b, p, n)
            raise
        done.append(before)
    return out


def copy_style(doc, lib, source, drivers):
    """Give runs the look of another one: its style, and its own changes when it is detached."""
    name, own = meta.get(source, meta.ASSEMBLY), None
    if is_detached(source):
        own = meta.params(source)[cabstyle.OWN]
    out = []
    for d in drivers:
        prm = meta.params(d)
        prm.pop(cabstyle.OWN, None)
        if own is not None:
            prm[cabstyle.OWN] = copy.deepcopy(own)
        out.append(commit(doc, lib, d, prm, name))
    return out


def edit_style(doc, lib, name, changes):
    """Edit a style once and every run that uses it (and is not detached) is rebuilt. If one of
    them cannot be built, the style and all runs go back. The new version is saved in the model
    where the plugin can do that (styles.py), else in the user library. Returns the BuildResults."""
    old = lib.assembly(name)
    new = cabstyle.edited(old, changes)
    if new == old:
        return []
    st = _model_styles()
    if st is not None:
        def put(m):
            m.data, m.dirty = new, True
        return st.edit(doc, lib, name, put, "cabinet style", now=True).results
    was_user = lib.is_user_entry("assemblies", name)
    lib.save_assembly(name, new)
    try:
        return _rebuild(doc, lib, name)
    except Exception:
        if was_user:
            lib.save_assembly(name, old)
        else:
            from .. import library
            lib.remove_entry("assemblies", name, library.USER_ASSEMBLIES)
        _rebuild(doc, lib, name)
        raise


def _rebuild(doc, lib, name):
    return [engine.build(doc, d.Id, lib) for d in runs(doc, name) if not is_detached(d)]


def _shipped(lib):
    """The styles that came with the plugin (the library files that are not the user's)."""
    out = set()
    for section, path in lib._files():
        if section == "assemblies" and not os.path.basename(path).startswith("zz_"):
            with open(path, "r", encoding="utf-8") as f:
                out.update(k for k, v in json.load(f).items() if isinstance(v, dict) and v.get("kind") == KIND)
    return out


def is_changed(lib, name):
    """This style came with the plugin and was edited."""
    st = _model_styles()
    if st is not None:
        return st.changed_here(lib, name)
    return lib.is_user_entry("assemblies", name) and name in _shipped(lib)


def reset_style(doc, lib, name):
    """Drop the edits of a style that came with the plugin."""
    if not is_changed(lib, name):
        raise layout.LayoutError("'{}' has no edits to undo.".format(name))
    st = _model_styles()
    if st is not None:
        return st.reset(doc, lib, name, now=True).results
    from .. import library
    lib.remove_entry("assemblies", name, library.USER_ASSEMBLIES)
    return _rebuild(doc, lib, name)


def new_style(doc, lib, source, name, look=None):
    """A copy of a style under a new name (look = values to change in it). Nothing uses it yet."""
    name = (name or "").strip()
    if not name:
        raise layout.LayoutError("A style needs a name.")
    if name in lib.data["assemblies"]:
        raise layout.LayoutError("There is already a style called '{}'.".format(name))
    d = cabstyle.edited(lib.assembly(source), look or {})
    d["kind"] = KIND
    st = _model_styles()
    if st is not None:
        st.duplicate(doc, lib, source, name)
        if d != lib.assembly(name):
            def put(m):
                m.data, m.dirty = dict(d, based_on=source), True
            st.edit(doc, lib, name, put, "cabinet style")
    else:
        lib.save_assembly(name, d)
    return name


def detach(doc, lib, driver, changes=None):
    """The run keeps its look and stops following its style; changes only touch this run."""
    prm = meta.params(driver)
    name = meta.get(driver, meta.ASSEMBLY)
    prm[cabstyle.OWN] = cabstyle.detached(name, lib.assembly(name), prm, changes)
    return commit(doc, lib, driver, prm)


def attach(doc, lib, driver):
    """Back to the style."""
    prm = meta.params(driver)
    prm.pop(cabstyle.OWN, None)
    return commit(doc, lib, driver, prm)


# -- the new UI, when it is there -------------------------------------------------------------------
def register_ui():
    """Cabinets in the Styles tab, the toolbar, the search and the right-click menu (docs/UI.md)."""
    st = _model_styles()
    if st is not None:
        class CabinetStyles(st.KindStyles):
            def summary(self, lib, name):
                return cabstyle.summary(lib.assembly(name))

            def bands(self, lib, name):
                return []

            def assign(self, doc, lib, drivers, name):
                with undo(doc, "cabinet style"):
                    return set_style(doc, lib, drivers, name)

            def open_editor(self, doc, lib, name):
                from ..eto import cabinetstyle
                cabinetstyle.open_editor(doc, lib, name=name)
        st.register_kind(CabinetStyles(KIND, "Cabinets", "CB"))
    try:
        from .. import uicommands as ui
    except ImportError:
        return
    C, K = ui.Command, (KIND,)
    ui.register_tool(C("Cabinets", "CB", "MCCabinet", "Draw a run of cabinets along a wall. It divides itself equally.",
                       icon="cabinet", tool=True, words="kitchen vanity island bookcase millwork casework"))
    ui.register(C("Place or change a cabinet", "CP", "MCCabinetPiece", "Click a cabinet to make it a sink, drawers, a pantry, or to set its width.",
                  tool=True, kinds=K, words="sink range pantry drawers width pin appliance"))
    ui.register(C("Cabinet elevation", "CE", "MCCabinets", "Lay out a run on its elevation: types, widths, equal.",
                  kinds=K, words="equal width layout front"))
    ui.register(C("Cabinet style", "CS", "MCCabinetStyle", "Doors, finish, hardware, counter. Edit once and every run follows.",
                  kinds=K, words="door shaker finish hardware counter detach"))
    ui.register(C("Dimension cabinets", "CD", "MCCabinetDim", "Dimension runs in plan, in elevation or both. The dimensions follow every change.",
                  kinds=K, words="dimension strings measure"))


try:
    register_ui()
except Exception as ex:                 # the UI's own trouble never stops the cabinets
    print("Mind Canvas: the cabinet tools could not be added to the UI ({})".format(ex))
