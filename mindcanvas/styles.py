"""Styles: the assemblies, used the way a drawing program uses styles.

A style IS an assembly name, so every model made before this opens and builds as it did. What is new:

  * The active style of a kind is what the next wall / floor / ... is drawn with (cmd/ui.current_assembly).
  * A style can be edited in the model. The changed definition is saved IN THE MODEL (document text
    mindcanvas / styles, JSON {name: definition}) and laid over the library files (library.get), so a
    library file is never touched, other models keep the shipped version, and the .3dm carries its own styles.
    reset() goes back to the shipped one, save_to_library() makes one available everywhere.
  * One edit updates every assembly that uses the style, as one undo step. When that would take longer
    than AUTO_SECONDS (measured from the last builds) the style changes at once and `pending` lists the
    assemblies still to rebuild: the panel shows an Update button (update()).
  * detach() gives the selected walls a style of their own.

Layers show by what they do: Finish, Sheathing, Insulation, Structure, Air (function_of, set_function).

Another kind of object gets a list in the Styles tab with register_kind(KindStyles subclass instance).
"""

import copy
import json

import Rhino
import scriptcontext

from . import engine, library, meta, safe, timing, units

SECTION, ENTRY = "mindcanvas", "styles"
PENDING_KEY = "mindcanvas.styles.pending"
AUTO_SECONDS = 1.0          # a style edit rebuilds its walls right away up to this estimate
GUESS_SECONDS = 0.35        # for a wall that has not been built in this session
FUNCTIONS = ("Finish", "Sheathing", "Insulation", "Structure", "Air")
NEW_LAYER = {"name": "New layer", "component": "solid", "material": "Gypsum Board", "thickness": "1/2"}
MAX_THICKNESS = 48.0


class StyleError(Exception):
    """Something the user can fix; the message is shown as it is."""


# -- the model's table ---------------------------------------------------------------------------------
def key_of_model(doc=None):
    """The raw table of the active model ("" when it has none): changes exactly when its styles do."""
    doc = doc if doc is not None else Rhino.RhinoDoc.ActiveDoc
    if doc is None:
        return ""
    raw = doc.Strings.GetValue(SECTION, ENTRY)
    return raw if isinstance(raw, str) else ""


_reported = set()


def read(raw):
    """{name: definition} of a raw table. Anything unreadable is left out and reported once; the library's
    own version of that style is used instead."""
    if not raw:
        return {}
    bad = []
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("not a table")
    except ValueError:
        data, bad = {}, ["The styles saved in this model could not be read; the library's are used."]
    out = {}
    for name, d in data.items():
        if isinstance(d, dict) and d.get("kind") and ("layers" not in d or (isinstance(d["layers"], list) and d["layers"])):
            out[name] = d
        else:
            bad.append("The style '{}' saved in this model could not be read; it is ignored.".format(name))
    for m in bad:
        if m not in _reported:
            _reported.add(m)
            Rhino.RhinoApp.WriteLine("Mind Canvas: " + m)
    return out


def _store(doc, raw):
    if raw:
        doc.Strings.SetString(SECTION, ENTRY, raw)
    else:
        doc.Strings.Delete(SECTION, ENTRY)


def _on_undo(sender, e):
    """Undo / Redo of a style edit: put the table of before back, and remember the other way."""
    try:
        now = key_of_model(e.Document)
        e.Document.AddCustomUndoEvent("Mind Canvas styles", _on_undo, now)
        _store(e.Document, e.Tag or "")
    except Exception as ex:
        print("Mind Canvas styles (undo): {}".format(ex))


def write(doc, entries):
    """Save the model's table (inside the current undo step)."""
    old = key_of_model(doc)
    new = json.dumps(entries, sort_keys=True) if entries else ""
    if new == old:
        return
    try:
        doc.AddCustomUndoEvent("Mind Canvas styles", _on_undo, old)
    except Exception as ex:
        print("Mind Canvas styles: this edit can't be undone with Undo ({})".format(ex))
    _store(doc, new)


def table(doc):
    return read(key_of_model(doc))


def _put(doc, lib, name, definition):
    t = table(doc)
    if definition is None:
        t.pop(name, None)
    else:
        t[name] = definition
    write(doc, t)
    lib.set_model_entries(t, key_of_model(doc))


# -- reading a style ----------------------------------------------------------------------------------------
_INSULATION = ("insul", "wool", "batt", "xps", "polyiso", "foam", "cellulose")
_SHEATHING = ("sheath", "plywood", "osb", "deck", "barrier", "underlayment", "membrane", "retarder", "cover board",
              "flashing", "shield")


def function_of(spec):
    """What a (resolved) layer does."""
    c = spec.get("component", "solid")
    if c == "void":
        return "Air"
    if spec.get("core") or c in ("framing", "joists", "rafters"):
        return "Structure"
    if c in ("masonry", "strata", "shingles"):
        return "Finish"
    words = "{} {}".format(spec.get("material") or "", spec.get("name") or "").lower()
    if any(k in words for k in _INSULATION):
        return "Insulation"
    if c in ("membrane", "deck") or any(k in words for k in _SHEATHING):
        return "Sheathing"
    return "Finish"


def model_of(lib, name):
    from . import asmedit
    return asmedit.AssemblyModel(lib, name)


_bands = {}


def bands(lib, name):
    """[(function, inches, layer name)] of a style, exterior / top first ([] for kinds without layers)."""
    k = (name, lib.version)
    if k not in _bands:
        if len(_bands) > 400:
            _bands.clear()
        m = model_of(lib, name)
        _bands[k] = [(function_of(m.resolved(i)), m.thickness_in(i), m.field(i, "name"))
                     for i in range(len(m.layers))] if m.has_layers else []
    return _bands[k]


def thickness(lib, name):
    return sum(b[1] for b in bands(lib, name))


def show_inches(v):
    """5.5 -> 5 1/2" (what the layer boxes show and read)."""
    n = int(round(abs(v) * 64))
    whole, f, d = n // 64, n % 64, 64
    while f and f % 2 == 0:
        f, d = f // 2, d // 2
    s = " ".join(x for x in ("{}".format(whole) if whole or not f else "", "{}/{}".format(f, d) if f else "") if x)
    return ("-" if v < 0 else "") + s + '"'


def parse_inches(text):
    """A layer thickness: 5 1/2, 5-1/2", .75, 140mm."""
    try:
        v = units.parse_length(str(text).strip())
    except ValueError:
        raise StyleError("Try a thickness in inches, like 5 1/2.")
    if not 0 < v <= MAX_THICKNESS:
        raise StyleError("A layer is between 1/64\" and {:.0f}\" thick.".format(MAX_THICKNESS))
    return v


# -- who uses it --------------------------------------------------------------------------------------------------
def users(doc, name):
    """The assemblies that build from a style (ones with layers of their own don't follow its layers)."""
    return [d for d in meta.all_drivers(doc) if meta.get(d, meta.TYPE) != "opening"
            and (meta.get(d, meta.ASSEMBLY) == name or name in _zone_styles(d))]


def _zone_styles(d):
    """The styles of the lower parts of a wall split by height (zones)."""
    if '"zones"' not in (d.Attributes.GetUserString(meta.PARAMS) or ""):
        return ()
    return set(z.get("style") for z in meta.params(d).get("zones") or [] if isinstance(z, dict))


def usage(doc):
    """{style name: how many assemblies use it}, in one pass over the model."""
    out = {}
    for d in meta.all_drivers(doc):
        if meta.get(d, meta.TYPE) != "opening":
            for n in set([meta.get(d, meta.ASSEMBLY)]) | set(_zone_styles(d)):
                out[n] = out.get(n, 0) + 1
    return out


def own_layers(d):
    return bool(meta.params(d).get("layers"))


def estimate(drivers):
    """Seconds a rebuild of these should take, from their last builds."""
    return sum(engine.SECONDS.get(str(d.Id), GUESS_SECONDS) for d in drivers)


# -- waiting walls ---------------------------------------------------------------------------------------------------
def _pending():
    return scriptcontext.sticky.setdefault(PENDING_KEY, {})


def pending(doc, name=None):
    """The assemblies whose style changed but that are not rebuilt yet."""
    p = _pending()
    out = []
    for k in [k for k in p if k[0] == doc.RuntimeSerialNumber and name in (None, k[1])]:
        out += [d for d in users(doc, k[1]) if str(d.Id) in p[k]]
    return out


def update(doc, lib, name=None):
    """Rebuild what `pending` lists. Returns BuildResults."""
    ds = pending(doc, name)
    if not ds:
        return []
    with safe.edit(doc, "Mind Canvas: update walls to their style", [d.Id for d in ds], lib), \
            timing.span("style update", "{} assemblies".format(len(ds))):
        out = engine.build_many(doc, ds, lib)
    for k in [k for k in _pending() if k[0] == doc.RuntimeSerialNumber and name in (None, k[1])]:
        del _pending()[k]
    return out


def _spread(doc, lib, name, ds, now):
    """Rebuild the users of a changed style, or leave them pending. Returns (results, how many wait)."""
    ds = [d for d in ds if not own_layers(d)]
    key = (doc.RuntimeSerialNumber, name)
    if ds and not now and estimate(ds) > AUTO_SECONDS:
        _pending()[key] = set(str(d.Id) for d in ds)
        return [], len(ds)
    out = engine.build_many(doc, ds, lib) if ds else []
    _pending().pop(key, None)
    return out, 0


class Change(object):
    """What an edit did: the style's name, BuildResults, how many assemblies still wait for `update`."""

    def __init__(self, name, results=(), waiting=0, count=0):
        self.name, self.results, self.waiting, self.count = name, list(results), waiting, count

    def message(self, kind="wall"):
        from . import props
        if self.waiting:
            return "Changed {}. {} still to update.".format(self.name, props.kind_label(kind, self.waiting))
        if self.count:
            return "Updated {}. {} picked up the change.".format(self.name, props.kind_label(kind, self.count))
        return "Updated {}.".format(self.name)


def _checked(m):
    bad = [p for p in m.problems() if "not in the library" not in p]
    if bad:
        raise StyleError(bad[0])
    return copy.deepcopy(m.data)


def edit(doc, lib, name, change, label="edit style", now=False):
    """change(AssemblyModel) edits a copy of the style; it is checked, saved in the model and every assembly
    using it rebuilds. On any failure the style and the walls stay as they were."""
    m = model_of(lib, name)
    old_names = [m.field(i, "name") for i in range(len(m.layers))] if m.has_layers else []
    change(m)
    d = _checked(m)
    if lib.shipped(name) is not None and not lib.is_model_entry(name):
        d.setdefault("based_on", name)
    ds = users(doc, name)
    before = table(doc)
    waiting = estimate(ds) > AUTO_SECONDS and not now

    def restore():
        write(doc, before)
        lib.set_model_entries(before, key_of_model(doc))

    with safe.edit(doc, "Mind Canvas: " + label, [] if waiting else [x.Id for x in ds], lib) as e, \
            timing.span("style edit", "{}, {} assemblies".format(name, len(ds))):
        e.on_failure(restore)
        _put(doc, lib, name, d)
        renamed = _renamed(old_names, [m.field(i, "name") for i in range(len(m.layers))] if m.has_layers else [])
        if renamed:
            _carry_overrides(doc, ds, *renamed)
        results, n = _spread(doc, lib, name, users(doc, name), now)
    return Change(name, results, n, len([x for x in ds if not own_layers(x)]))


def _renamed(old, new):
    diff = [i for i in range(min(len(old), len(new))) if old[i] != new[i]]
    return (old[diff[0]], new[diff[0]]) if len(old) == len(new) and len(diff) == 1 else None


def _carry_overrides(doc, drivers, old, new):
    """A wall's own settings for a layer are filed under the layer's name: they follow a rename."""
    from . import live
    with live.quiet():
        for d in drivers:
            prm = meta.params(d)
            ov = prm.get("overrides") or {}
            if old in ov and new not in ov:
                ov[new] = ov.pop(old)
                meta.write_driver(doc, d, meta.get(d, meta.TYPE), meta.get(d, meta.ASSEMBLY), prm)


# -- edits of layers ---------------------------------------------------------------------------------------------------
def set_thickness(doc, lib, name, i, inches, **kw):
    def change(m):
        t, member = m.snap(i, inches, True)
        m.set_thickness_in(i, t, member)
    return edit(doc, lib, name, change, "layer thickness", **kw)


def set_layer_name(doc, lib, name, i, text, **kw):
    text = str(text or "").strip()
    if not text:
        raise StyleError("A layer needs a name.")

    def change(m):
        if text in [m.field(j, "name") for j in range(len(m.layers)) if j != i]:
            raise StyleError("Another layer is already called '{}'.".format(text))
        m.set_field(i, "name", text)
    return edit(doc, lib, name, change, "layer name", **kw)


def set_material(doc, lib, name, i, material, **kw):
    return edit(doc, lib, name, lambda m: m.set_field(i, "material", material), "layer material", **kw)


_MAKE = {"Finish": ("solid", "Gypsum Board"), "Sheathing": ("solid", "Plywood Sheathing"),
         "Insulation": ("solid", "Mineral Wool Board"), "Air": ("void", None)}


def apply_function(m, i, function):
    """Make layer i of an AssemblyModel do something else: its component and a usual material for it. The
    structure keeps exactly one core layer (the location line and the joins follow it)."""
    spec = m.resolved(i)
    if function_of(spec) == function:
        return
    if m.kind != "wall" and "Structure" in (function, function_of(spec)):
        raise StyleError("A {}'s framing is set in More options.".format(m.kind))
    was_core = bool(spec.get("core"))
    others = [j for j in range(len(m.layers)) if j != i and function_of(m.resolved(j)) == "Structure"]
    if was_core and not others:
        raise StyleError("This is the wall's only structure. Make another layer Structure first.")
    if function == "Structure":
        t = m.thickness_in(i)
        m.set_field(i, "component", "framing")
        m.set_field(i, "material", "Wood Framing" if "Wood Framing" in m.lib.data["materials"] else "")
        m.set_field(i, "options", json.dumps({"system": "wood", "spacing": 16}))
        m.set_thickness_in(i, *m.snap(i, t if t >= 1.5 else 3.5))
        if not others:
            m.set_field(i, "core", True)
        return
    comp, mat = _MAKE[function]
    m.set_field(i, "component", comp)
    m.set_field(i, "material", mat if mat in m.lib.data["materials"] else "")
    m.set_field(i, "options", "")
    if was_core and others:
        m.set_field(others[0], "core", True)


def set_function(doc, lib, name, i, function, **kw):
    if function not in FUNCTIONS:
        raise StyleError("Unknown layer type '{}'.".format(function))
    return edit(doc, lib, name, lambda m: apply_function(m, i, function), "layer type", **kw)


def add_layer(doc, lib, name, **kw):
    return edit(doc, lib, name, lambda m: m.add(None, dict(NEW_LAYER)), "add layer", **kw)


def remove_layer(doc, lib, name, i, **kw):
    def change(m):
        if len(m.layers) < 2:
            raise StyleError("A style needs at least one layer.")
        core = bool(m.resolved(i).get("core"))
        m.remove(i)
        if core and m.kind == "wall":
            left = [j for j in range(len(m.layers)) if function_of(m.resolved(j)) == "Structure"]
            if not left:
                raise StyleError("This is the wall's only structure. Make another layer Structure first.")
            m.set_field(left[0], "core", True)
    return edit(doc, lib, name, change, "remove layer", **kw)


def move_layer(doc, lib, name, i, j, **kw):
    return edit(doc, lib, name, lambda m: m.move_to(i, j), "move layer", **kw)


# -- whole styles -----------------------------------------------------------------------------------------------------------
def free_name(lib, base):
    name, n = base, 2
    while name in lib.data["assemblies"]:
        name, n = "{} {}".format(base, n), n + 1
    return name


def duplicate(doc, lib, name, new_name=None):
    """A copy of a style, saved in the model. Returns its name."""
    new = free_name(lib, new_name or name + " copy")
    d = copy.deepcopy(lib.assembly(name))
    d["based_on"] = d.get("based_on") or name
    with safe.edit(doc, "Mind Canvas: new style"):
        _put(doc, lib, new, d)
    return new


def rename(doc, lib, name, new):
    """Give a style another name; everything using it keeps using it. A shipped style keeps its name in the
    library: the model gets a copy under the new one."""
    new = str(new or "").strip()
    if new == name:
        return Change(name)
    if not new:
        raise StyleError("A style needs a name.")
    if new in lib.data["assemblies"]:
        raise StyleError("There is already a style called '{}'.".format(new))
    from . import live
    from .cmd import ui
    d = copy.deepcopy(lib.assembly(name))
    kind = d.get("kind", "wall")
    ds = users(doc, name)
    active = ui.current_assembly(lib, kind, doc) == name
    before = table(doc)

    def restore():
        write(doc, before)
        lib.set_model_entries(before, key_of_model(doc))

    with safe.edit(doc, "Mind Canvas: rename style", [x.Id for x in ds], lib) as e:
        e.on_failure(restore)
        t = table(doc)
        t.pop(name, None)
        t[new] = d
        write(doc, t)
        lib.set_model_entries(t, key_of_model(doc))
        with live.quiet():
            for x in ds:
                prm, asm = meta.params(x), meta.get(x, meta.ASSEMBLY)
                for z in prm.get("zones") or []:
                    if z.get("style") == name:
                        z["style"] = new
                meta.write_driver(doc, x, meta.get(x, meta.TYPE), new if asm == name else asm, prm)
    p = _pending().pop((doc.RuntimeSerialNumber, name), None)
    if p:
        _pending()[(doc.RuntimeSerialNumber, new)] = p
    if active:
        ui.set_current_assembly(kind, new, doc)
    return Change(new, count=len(ds))


def can_delete(doc, lib, name):
    """(True, "") or (False, why)."""
    from . import props
    ds = users(doc, name)
    if ds:
        return False, "{} is used by {}. Give them another style first.".format(
            name, props.kind_label(meta.get(ds[0], meta.TYPE), len(ds)))
    if not lib.is_model_entry(name):
        return False, "{} comes with the library, so it stays. It only shows here when you use it.".format(name)
    if lib.shipped(name) is not None:
        return False, "{} comes with the library. Use Reset to undo this model's changes to it.".format(name)
    return True, ""


def delete(doc, lib, name):
    ok, why = can_delete(doc, lib, name)
    if not ok:
        raise StyleError(why)
    with safe.edit(doc, "Mind Canvas: delete style"):
        _put(doc, lib, name, None)


def changed_here(lib, name):
    """This model changed a style that comes with the library."""
    return lib.is_model_entry(name) and lib.shipped(name) is not None


def reset(doc, lib, name, now=False):
    """Drop this model's changes to a library style."""
    if not changed_here(lib, name):
        raise StyleError("{} has no changes in this model.".format(name))
    ds = users(doc, name)
    before = table(doc)

    def restore():
        write(doc, before)
        lib.set_model_entries(before, key_of_model(doc))

    waiting = estimate(ds) > AUTO_SECONDS and not now
    with safe.edit(doc, "Mind Canvas: reset style", [] if waiting else [x.Id for x in ds], lib) as e:
        e.on_failure(restore)
        _put(doc, lib, name, None)
        results, n = _spread(doc, lib, name, users(doc, name), now)
    return Change(name, results, n, len(ds))


def save_to_library(lib, name):
    """Offer a style of this model in every model (library/assemblies/zz_user_assemblies.json)."""
    if lib.shipped(name) is not None and not lib.is_user_entry("assemblies", name) \
            and "zz_user" not in lib.sources.get(("assemblies", name), ""):
        raise StyleError("The library already has its own '{}'. Rename yours first.".format(name))
    return lib.save_assembly(name, copy.deepcopy(lib.assembly(name)))


def assign(doc, lib, drivers, name):
    """Give assemblies a style (one undo step, all or nothing)."""
    kind = lib.assembly(name).get("kind", "wall")
    ds = [d for d in drivers if meta.get(d, meta.TYPE) == kind
          and (meta.get(d, meta.ASSEMBLY) != name or own_layers(d))]
    if not ds:
        return []
    from . import wallmasses
    with safe.edit(doc, "Mind Canvas: style", [d.Id for d in ds], lib), \
            timing.span("give style", "{} assemblies".format(len(ds))):
        if kind == "wall" and any(wallmasses.mass_of(doc, d) is not None for d in ds):
            return [engine.set_assembly(doc, d, name, lib) for d in ds]     # masses re-derive one by one
        from . import live
        with live.quiet():
            for d in ds:
                prm = meta.params(d)
                prm.pop("layers", None)
                meta.write_driver(doc, d, kind, name, prm)
        return engine.build_many(doc, [doc.Objects.FindId(d.Id) for d in ds], lib)


def detach(doc, lib, drivers):
    """Give these walls a style of their own: a copy of theirs (with the layers they were given), so later
    edits of the original skip them. Returns the new style's name."""
    from . import live
    kinds = set(meta.get(d, meta.TYPE) for d in drivers)
    names = set(meta.get(d, meta.ASSEMBLY) for d in drivers)
    if not drivers or len(kinds) != 1 or len(names) != 1:
        raise StyleError("Select walls that share one style, then detach.")
    name = names.pop()
    d0 = copy.deepcopy(lib.assembly(name))
    stacks = [meta.params(d).get("layers") for d in drivers]
    if any(s != stacks[0] for s in stacks[1:]):
        raise StyleError("These walls have different layers of their own. Detach them one at a time.")
    if stacks[0]:
        d0["layers"] = copy.deepcopy(stacks[0])
    d0["based_on"] = d0.get("based_on") or name
    new = free_name(lib, name + " (detached)" if "(detached)" not in name else name)
    before = table(doc)

    def restore():
        write(doc, before)
        lib.set_model_entries(before, key_of_model(doc))

    with safe.edit(doc, "Mind Canvas: detach from style", [d.Id for d in drivers], lib) as e:
        e.on_failure(restore)
        _put(doc, lib, new, d0)
        with live.quiet():                  # the same layers: nothing to rebuild
            for d in drivers:
                prm = meta.params(d)
                prm.pop("layers", None)
                meta.write_driver(doc, d, meta.get(d, meta.TYPE), new, prm)
    return new


# -- other kinds of objects ----------------------------------------------------------------------------------------------------
class KindStyles(object):
    """What the Styles tab needs from one kind of object. The default serves every kind that keeps its
    styles as library assemblies of `kind`; subclass it for anything else and pass an instance to
    register_kind. (Its fields in the Properties panel: props.FIELDS[kind], props.ACTIONS[kind].)"""

    draws_with = ""                     # the key of the tool that uses the active style, e.g. "W"

    def __init__(self, kind, title, draws_with=""):
        self.kind, self.title, self.draws_with = kind, title, draws_with

    def names(self, lib):
        return lib.assemblies(self.kind)

    def active(self, doc, lib):
        from .cmd import ui
        return ui.current_assembly(lib, self.kind, doc)

    def activate(self, doc, lib, name):
        from .cmd import ui
        from . import launch
        ui.set_current_assembly(self.kind, name, doc)
        launch.style_picked()

    def summary(self, lib, name):
        b = bands(lib, name)
        return "{} · {} layers".format(show_inches(sum(x[1] for x in b)), len(b)) if b else ""

    def bands(self, lib, name):
        """[(function, relative width, tooltip)] for the swatch, or [] to use picture()."""
        return bands(lib, name)

    def picture(self, lib, name, width, height):
        """An Eto bitmap when there are no bands."""
        from .eto import tiles
        return tiles.bitmap(lib, self.kind, name, width, height)

    def assign(self, doc, lib, drivers, name):
        return assign(doc, lib, drivers, name)

    def editable(self, lib, name):
        """True: the layer editor in the tab. False: open_editor()."""
        return bool(bands(lib, name))

    def open_editor(self, doc, lib, name):
        from .eto import visual
        visual.VisualAssemblyEditor(doc, lib, name=name, drivers=[]).show()


_KINDS = []


def register_kind(provider):
    """Add (or replace) a kind's list in the Styles tab."""
    for i, k in enumerate(_KINDS):
        if k.kind == provider.kind:
            _KINDS[i] = provider
            return provider
    _KINDS.append(provider)
    return provider


def style_kinds():
    return list(_KINDS)


def kind_styles(kind):
    for k in _KINDS:
        if k.kind == kind:
            return k
    return None


for _k, _t, _key in (("wall", "Walls", "W"), ("curtain_wall", "Curtain walls", "CW"), ("floor", "Floors", "FL"),
                     ("roof", "Roofs", "RF"), ("stair", "Stairs", "ST")):
    register_kind(KindStyles(_k, _t, _key))
