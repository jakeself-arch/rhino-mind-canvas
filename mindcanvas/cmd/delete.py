"""MCDelete: remove the selected walls, floors, roofs, stairs, windows and doors with everything that belongs to them,
the drawn line included. What was joined to them closes up again."""

from .. import library, props, remove
from . import pick, ui


def run():
    doc = ui.doc()
    ds, _ = pick.some(doc, "Click what to delete")
    if not ds:
        return ui.Result.Cancel
    words = ", ".join(props.kind_label(k, len(g)) for k, g in props.by_kind(ds))
    n, notes = remove.delete(doc, ds, library.get())
    doc.Objects.UnselectAll()
    doc.Views.Redraw()
    ui.say("Deleted {}. Ctrl+Z brings {} back.".format(words, "it" if n == 1 else "them"))
    for s in notes:
        ui.say("  " + s)
    return ui.Result.Success if n else ui.Result.Failure
