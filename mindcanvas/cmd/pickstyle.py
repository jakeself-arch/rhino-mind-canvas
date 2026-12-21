"""MCPickStyle (PS): click a wall (or floor, roof, curtain wall) to copy its style. With others of its kind selected
they take it; with nothing selected it becomes the active style, the one you draw with next. Only the style is
copied: MCMatch copies heights and other settings too."""

from .. import library, meta, props, safe, styles
from . import pick, ui


def run():
    doc = ui.doc()
    lib = library.get()
    ds = [d for d in props.selected(doc) if meta.get(d, meta.TYPE) not in (None, "opening")]
    kinds = set(meta.get(d, meta.TYPE) for d in ds)
    src = pick.one(doc, "Click one to copy its style" + (" to the selection" if ds else ""),
                   tuple(kinds) if kinds else ("wall", "curtain_wall", "floor", "roof", "stair"))
    if src is None:
        return ui.Result.Cancel
    kind, name = meta.get(src, meta.TYPE), meta.get(src, meta.ASSEMBLY)
    if meta.params(src).get("layers"):
        ui.say("That one has layers of its own on top of '{}'; only the style is copied. Detach it first to copy those.".format(name))
    todo = [d for d in ds if d.Id != src.Id and meta.get(d, meta.TYPE) == kind]
    if not todo:
        styles.kind_styles(kind).activate(doc, lib, name)
        ui.say("{} is now the style you draw with.".format(name))
        return ui.Result.Success
    try:
        styles.assign(doc, lib, todo, name)
    except (safe.EditFailed, styles.StyleError) as ex:
        return pick.say_failed(ex)
    ui.say("{} now {} {}.".format(props.kind_label(kind, len(todo)).capitalize(), "uses" if len(todo) == 1 else "use", name))
    pick.keep(doc, [d.Id for d in todo])
    return ui.Result.Success
