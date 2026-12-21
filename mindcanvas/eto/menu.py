"""The right-click menu (and the panel's ... button): the actions for what is selected, from
uicommands.menu_for. MCActions opens it at the mouse."""

from .. import launch, library, meta, props, uicommands
from . import kit


def state_of(doc, lib, ds):
    from ..viewport import overlay
    st = overlay.state()
    return {"faces": st["dims_mode"] == "faces", "dims": st["dims_on"], "count": len(ds),
            "door": bool(ds) and meta.get(ds[0], meta.TYPE) == "opening" and any(props.is_door(lib, d) for d in ds)}


def items(doc):
    """[(text, key, fn, checked, danger)] for the selection (the first kind of a mixed one)."""
    lib = library.get()
    groups = props.by_kind(props.selected(doc))
    kind, ds = groups[0] if groups else (None, [])
    out = []
    for i in uicommands.menu_for(kind, state_of(doc, lib, ds)):
        if i.danger and out:
            out.append(None)
        fn = (lambda c=i.command: launch.command(c)) if i.command else (lambda a=i.action: act(a))
        out.append((i.text, i.key, fn, False, i.danger))
    return out


def act(name):
    """The actions that belong to the panel."""
    from . import workspace
    launch.later(lambda: workspace.act(name))


def popup(doc, control=None):
    return kit.popup(control, items(doc))
