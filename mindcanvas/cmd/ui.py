"""Shared helpers for commands. Settings and questions go through ask.py: they show in the panel."""

import Rhino
import scriptcontext

from .. import ask, meta, units

RI = ask
Result = Rhino.Commands.Result


def doc():
    return Rhino.RhinoDoc.ActiveDoc


def say(msg):
    """A sentence for the person: in the command history, and at the bottom of the panel when it is open."""
    Rhino.RhinoApp.WriteLine(msg)
    ask.tell(msg)


def report(result, label="Built"):
    say("{} {} parts in {:.2f}s.".format(label, len(result.part_ids), result.seconds))
    for w in result.warnings:
        say("  warning: " + w)
    joined = getattr(result, "joined", None) or []
    if joined:
        say("  + rebuilt {} joined assemblies ({} parts).".format(len(joined), sum(len(r.part_ids) for r in joined)))
        for r in joined:
            for w in r.warnings:
                say("  warning (joined): " + w)


def _idx(ret):
    """The index an AddOption call answers (Rhino's own also hand the value back)."""
    return ret[0] if isinstance(ret, tuple) else ret


def pick_from_list(title, message, items, default=None):
    """One of a list, chosen in the panel (ask.pick). A command that already shows settings has it as one of them."""
    if not items:
        say("Nothing to choose from.")
        return None
    i = ask.pick(message, items, default)
    return str(items[i]) if i is not None else None


LAST_ASSEMBLY = "mindcanvas.last_assembly."


DOC_SECTION = "mindcanvas"


def current_assembly(lib, kind, doc_=None):
    """The assembly the next MCWall / MCFloor / ... builds: the last one used in this Rhino
    session, else the one saved with the model, else the library's first. Never asks."""
    names = lib.assemblies(kind)
    name = scriptcontext.sticky.get(LAST_ASSEMBLY + kind)
    if name not in names:
        d = doc_ or doc()
        name = d.Strings.GetValue(DOC_SECTION, "current." + kind) if d is not None else None
    if name not in names:
        name = names[0] if names else None
    return name


def set_current_assembly(kind, name, doc_=None):
    scriptcontext.sticky[LAST_ASSEMBLY + kind] = name
    d = doc_ or doc()
    if d is not None and name:
        d.Strings.SetString(DOC_SECTION, "current." + kind, name)


def pick_assembly(lib, kind, title="Mind Canvas"):
    names = lib.assemblies(kind)
    choice = pick_from_list(title, "Choose a {} assembly".format(kind), names, current_assembly(lib, kind))
    if choice:
        set_current_assembly(kind, choice)
    return choice


def select_drivers(prompt, kind=None, allow_all=False):
    """Select assemblies by clicking their driver curve OR any of their parts.
    Returns a list of driver objects. With allow_all, Enter = every driver."""
    d = doc()
    go = RI.Custom.GetObject()
    go.SetCommandPrompt(prompt + (" (Enter for all)" if allow_all else ""))
    go.SubObjectSelect = False
    go.GroupSelect = False
    go.EnablePreSelect(True, True)
    go.AcceptNothing(allow_all)

    def _ok(rh_obj, geom, ci):
        drv = meta.driver_of(d, rh_obj)
        return drv is not None and (kind is None or meta.get(drv, meta.TYPE) == kind)

    go.SetCustomGeometryFilter(RI.Custom.GetObjectGeometryFilter(_ok))
    res = go.GetMultiple(1, 0)
    if res == RI.GetResult.Nothing and allow_all:
        return meta.all_drivers(d, kind)
    if go.CommandResult() != Result.Success:
        return []
    out, seen = [], set()
    for i in range(go.ObjectCount):
        drv = meta.driver_of(d, go.Object(i).Object())
        if drv is not None and drv.Id not in seen:
            seen.add(drv.Id)
            out.append(drv)
    d.Objects.UnselectAll()
    return out


def length_option(value_inches, doc_):
    """A length setting: its CurrentValue is in model units, it shows and is typed as 8' 6"."""
    return ask.Number(units.to_model(doc_, value_inches), scale=units.inch_scale(doc_))


def add_option_double(getter, name, opt, label=None, tip=None):
    return _idx(getter.AddOptionDouble(name, opt, label=label, tip=tip))


def add_option_toggle(getter, name, opt, label=None, tip=None):
    return _idx(getter.AddOptionToggle(name, opt, label=label, tip=tip))


def add_option_list(getter, name, values, current, labels=None, label=None, tip=None, look=None):
    return _idx(getter.AddOptionList(name, list(values), current, labels=labels, label=label, tip=tip, look=look))


def add_option_style(getter, lib, kind, current, name="Style", label=None, names=None):
    """The styles of a kind with their layers. style_option reads the one picked."""
    names = names or lib.assemblies(kind)
    return add_option_list(getter, name, names, names.index(current) if current in names else 0, labels=names, label=label,
                           look="style:" + kind)


def style_option(getter, lib, kind):
    """The style picked in an add_option_style: it is what the next ones are drawn with too."""
    name = lib.assemblies(kind)[getter.Option().CurrentListOptionIndex]
    set_current_assembly(kind, name)
    return name


def add_option_text(getter, name, value, label=None, tip=None, check=None, hint=""):
    """A box with a text. What was typed: option_text(getter). check(text) raises ValueError, with a sentence, when it
    can't be used."""
    return _idx(getter.AddOptionText(name, value, label=label, tip=tip, check=check, hint=hint))


def option_text(getter):
    return str(getter.Option().StringOptionValue or "").strip()


def option_length(getter):
    """A length typed into a text setting, in inches. None, with a sentence, when it is not one."""
    t = option_text(getter)
    try:
        return units.parse_length(t)
    except (ValueError, ZeroDivisionError):
        say("'{}' is not a length. {}".format(t, ask.LENGTH_HINT))
        return None
