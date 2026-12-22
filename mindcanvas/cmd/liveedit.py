"""The loop behind the commands that change what is selected (MCEdit, MCEditFloor, MCJoin ...): their settings show in the
panel with the values things have now, and each change rebuilds at once. Nothing waits for Enter. A change that can't be
built says why and leaves everything as it was. Undo takes the last change back while the command runs; after it,
Ctrl+Z takes back all of them.

    run(drivers, fields, actions, title)
        fields      props.Field: the ones the Properties tab uses, and a command's own with get and put
        actions     (name, label, fn): a button; fn(drivers) does the work, fn may return "end"
        snap        {"on": True}: windows and doors land on the brick coursing (a check box)
"""

from .. import ask, engine, library, meta, props, safe
from ..openings import core
from . import pick, ui

RI = ask


def option_name(key):
    """'base_offset' -> 'BaseOffset'."""
    return "".join(w[:1].upper() + w[1:] for w in str(key).split("_"))


def add(gg, lib, ds, f):
    """The option of a field with what the drivers have now. -> (its index, fn() -> the value it got)."""
    v, mixed = props.common(lib, ds, f)
    name, off = option_name(f.key), v is None or mixed
    if f.type == "bool":
        i = ui.add_option_toggle(gg, name, RI.Custom.OptionToggle(bool(v), "No", "Yes"), label=f.label)
        read = gg.Value
    elif f.type in ("choice", "assembly"):
        kind = meta.get(ds[0], meta.TYPE)
        if f.type == "assembly":
            values = core.type_names(lib) if kind == "opening" else lib.assemblies(kind)
        else:
            values = [str(x) for x in f.choices]
        if v is not None and str(v) not in values:
            values = values + [str(v)]
        at = values.index(str(v)) if v is not None else 0
        if f.type == "assembly":
            i = ui.add_option_style(gg, lib, kind, v, name, label="Type" if kind == "opening" else "Style", names=values)
        else:
            i = ui.add_option_list(gg, name, values, at, labels=[props.label(x) for x in values], label=f.label)
        read = lambda: values[gg.Value()]
    elif f.type == "text":
        i = ui.add_option_text(gg, name, "" if v is None else str(v), label=f.label, check=f.check)
        read = gg.Value
    else:
        n = ask.Number(v or 0.0, scale=1.0 if f.type == "length" else None)
        i = ui.add_option_double(gg, name, n, label=f.label)
        read = lambda: round(gg.Value(), 4)
    gg.Varies(i, off)
    return i, read


def alive(doc, ids):
    out = [doc.Objects.FindId(i) for i in ids]
    return [d for d in out if d is not None and not d.IsDeleted]


def snapshot(ds):
    return [(d.Id, meta.get(d, meta.TYPE), meta.get(d, meta.ASSEMBLY), dict(meta.params(d)), meta.get(d, core.HOST)) for d in ds]


def put_back(doc, lib, saved):
    hosts = {}
    for i, kind, name, prm, host in saved:
        d = doc.Objects.FindId(i)
        if d is None or d.IsDeleted:
            continue
        if kind == "opening":
            with engine._quiet():
                core.write(doc, d, name, prm, host)
            h = core.host_of(doc, doc.Objects.FindId(i))
            if h is not None:
                hosts[str(h.Id)] = h
        else:
            engine.rebuild_as(doc, d, name, prm, lib)
    for h in hosts.values():
        engine.build(doc, h.Id, lib)


def tell(what, rs):
    ui.say("{}. Rebuilt {} in {:.2f}s.".format(what, len(rs), sum(r.seconds for r in rs)))
    for r in rs:
        for w in r.warnings:
            ui.say("  warning: " + w)


def run(drivers, fields, actions=(), title="", snap=None):
    doc, lib = ui.doc(), library.get()
    ids = [d.Id for d in drivers]
    undo, n = [], 0
    pick.keep(doc, ids)
    while True:
        ds = alive(doc, ids)
        if not ds:
            break
        gg = RI.Custom.GetOption()
        gg.SetCommandPrompt("{}: each change shows at once (Enter when done)".format(title or props.kind_label(meta.get(ds[0], meta.TYPE), len(ds))))
        gg.AcceptNothing(True)
        gg.AcceptUndo(bool(undo))
        use = {}
        for f in fields:
            i, read = add(gg, lib, ds, f)
            use[i] = (f, read)
        i_snap = ui.add_option_toggle(gg, "SnapHead", RI.Custom.OptionToggle(snap["on"], "No", "Yes")) if snap is not None else -1
        for name, label, fn in actions:
            use[gg.AddOption(name, label=label)] = (fn, None)
        res = gg.Get()
        if res == RI.GetResult.Undo and undo:
            put_back(doc, lib, undo.pop())
            ui.say("Took the last change back.")
            pick.keep(doc, ids)
            continue
        if res != RI.GetResult.Option:
            break
        i = gg.OptionIndex()
        if i == i_snap:
            snap["on"] = bool(gg.Value())
            continue
        what, read = use[i]
        before = snapshot(ds)
        try:
            if read is None:
                if what(ds) == "end":
                    n += 1
                    break
            else:
                rs = props.apply(doc, lib, ds, what, read(), snap["on"] if snap is not None else True)
                if rs:
                    tell(what.label, rs)
        except (safe.EditFailed, ValueError) as ex:
            ui.say(str(ex))
            continue
        lib = library.get()
        now = snapshot(alive(doc, ids))
        if now != before:
            undo.append(before)
            n += 1
        pick.keep(doc, ids)
    return ui.Result.Success if n else ui.Result.Nothing
