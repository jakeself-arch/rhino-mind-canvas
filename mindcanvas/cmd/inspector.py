"""MCInspector (I): the Properties panel. It follows the selection; what you change there rebuilds at once, as one undo
step. Its other tab holds the styles (MCStyles)."""

from . import ui


def run():
    from ..eto import inspector, workspace
    from ..viewport import overlay
    inspector.enable_double_click()
    if overlay.state()["hooks"] is None and not overlay.state().get("off"):
        overlay.enable(True, True)
    workspace.open_panel("properties")
    return ui.Result.Success
