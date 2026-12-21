"""The colors and fonts of the cabinet pictures, windows and previews, by purpose.

They come from the design guide through mindcanvas/theme.py (design/tokens.json). Where the plugin
does not have that module, or a token is missing, FALLBACK is used: the colors of the curtain-wall grid
editor and of the older previews, so the cabinets look like the windows beside them."""

TOKENS = {
    "ink": "color.text.primary", "muted": "color.text.muted", "soft": "color.line.key_hint", "wash": "color.surface.track",
    "paper": "color.surface.field", "selected": "color.state.selected", "measure": "canvas.on_light.measure",
    "hover": "canvas.on_light.measure", "held": "color.state.locked", "error": "color.text.danger", "active": "color.state.active",
}
FALLBACK = {
    "ink": (30, 32, 36), "muted": (110, 114, 120), "soft": (205, 208, 212), "wash": (244, 244, 245), "paper": (255, 255, 255),
    "selected": (240, 128, 0), "measure": (110, 114, 120), "hover": (0, 122, 230), "held": (30, 32, 36),
    "error": (215, 40, 40), "active": (0, 120, 215),
}
CANVAS = {"halo": None, "preview": (255, 120, 0), "hover": (0, 122, 230), "blocked": (120, 124, 130)}


def _theme():
    try:
        from .. import theme
        return theme
    except ImportError:
        return None


def _read(fn, otherwise):
    """fn(theme), or `otherwise` without the module or the token."""
    t = _theme()
    if t is None:
        return otherwise
    try:
        return fn(t)
    except (t.ThemeError, KeyError, AttributeError, TypeError, ValueError):
        return otherwise


def color(name):
    return _read(lambda t: tuple(t.rgb(TOKENS[name])), FALLBACK[name])


class Colors(object):
    """look.Colors().ink ...: every color of a picture, read once."""

    def __init__(self):
        for k in TOKENS:
            setattr(self, k, color(k))


def number(token, otherwise=None):
    return _read(lambda t: t.num(token), otherwise)


def font(token):
    """(family names, points, strong) of a text style, or None: the system's font."""
    def read(t):
        f = t.font(token)
        return list(f.families), f.pt, f.strong
    return _read(read, None)


def canvas(background):
    """The preview's colors on a viewport background (r, g, b): halo (None: none), preview, hover, blocked."""
    def read(t):
        c = t.canvas(background)
        return {"halo": c["halo"], "preview": c["selected"], "hover": c["measure"], "blocked": c["structure"]}
    return _read(read, dict(CANVAS))
