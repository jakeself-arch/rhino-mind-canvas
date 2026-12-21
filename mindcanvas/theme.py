"""Every color, font, size and line of the Rhino Mind UI, in one swappable place.

    theme.rgb("color.state.selected")           (236, 0, 140)
    theme.rgba("control.button.hover.fill")     (229, 247, 253, 255), or None: draw nothing
    theme.num("size.tool")                      pixels at 100% scaling
    theme.pen("line.divider")                   (width, dash pattern in pixels or ())
    theme.font("body")                          Font: families, strong, pt, px, capitals
    theme.icon("wall")                          strokes on a 24 x 24 grid: [[(x, y), ...], ...]
    theme.canvas((157, 163, 170))               the viewport's colors that read on that background

The values are the approved mockup's (design_defaults.json beside this module). A file design/tokens.json in
the project folder with the same names restyles everything; what it leaves out, or a file that can't be read,
falls back to the built-in value (reported in `warnings`), so a typo there never stops the plugin. No Rhino
or Eto here.
"""

import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(os.path.dirname(HERE), "design", "tokens.json")
FALLBACK = os.path.join(HERE, "design_defaults.json")

_REF = re.compile(r"^\{([A-Za-z0-9_.]+)\}$")
_state = {"files": None, "seen": {}}
warnings = []


class ThemeError(Exception):
    pass


def _warn(msg):
    if msg not in warnings:
        warnings.append(msg)


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            return d
        raise ValueError("not a table of tokens")
    except (IOError, OSError, ValueError) as ex:
        _warn("{} could not be read ({}); the built-in look is used.".format(os.path.basename(path), ex))
        return {}


def reload(path=None):
    del warnings[:]
    path = path or FILE
    _state["files"] = [_read(path) if os.path.exists(path) else {}, _read(FALLBACK)]
    _state["seen"] = {}


def _raw(data, name):
    node = data
    for part in name.split("."):
        if not isinstance(node, dict) or part not in node:
            raise ThemeError("No design token '{}'".format(name))
        node = node[part]
    return node


def _resolve(data, value, trail):
    if isinstance(value, dict):
        return dict((k, _resolve(data, v, trail)) for k, v in value.items())
    m = _REF.match(value) if isinstance(value, str) else None
    if m is None:
        return value
    if m.group(1) in trail:
        raise ThemeError("Design tokens point at each other: " + " > ".join(trail))
    return _resolve(data, _raw(data, m.group(1)), trail + (m.group(1),))


def _find(name, convert):
    """convert(value) of a token, from the first file where that works."""
    if _state["files"] is None:
        reload()
    key = (name, convert)
    if key not in _state["seen"]:
        err = None
        for i, data in enumerate(_state["files"]):
            try:
                _state["seen"][key] = convert(_resolve(data, _raw(data, name), (name,)))
                break
            except (ThemeError, TypeError, ValueError, KeyError, AttributeError) as ex:
                err = ex
                if i == 0 and data and not name.endswith(".fade"):
                    _warn("Design token '{}': {}; the built-in value is used.".format(name, ex))
        else:
            raise ThemeError("Design token '{}': {}".format(name, err))
    return _state["seen"][key]


def _same(v):
    return v


def _rgba(v):
    if v is None:
        return None
    alpha = 1.0
    if isinstance(v, dict):
        v, alpha = v["color"], float(v.get("alpha", 1.0))
    h = str(v).lstrip("#")
    if len(h) != 6:
        raise ValueError("'{}' is not a #RRGGBB color".format(v))
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) + (int(round(alpha * 255)),)


def _pen(v):
    if isinstance(v, dict):
        return float(v.get("width", 1)), tuple(float(x) for x in (v.get("pattern") or ()))
    return float(v), ()


def fade(name):
    """A radial fade of a control's state, ((r, g, b, a) in the middle, (r, g, b, a) at the edges), or None when
    that state is a plain plate. Token: {"center": color, "edge": color}; without an edge it fades to nothing."""
    try:
        v = _find(name + ".fade", _same)
    except ThemeError:
        return None
    if not v:
        return None
    try:
        a = _rgba(v["center"])
        return a, _rgba(v["edge"]) if v.get("edge") else a[:3] + (0,)
    except (KeyError, TypeError, ValueError) as ex:
        _warn("Design token '{}.fade': {}; a plain plate is used.".format(name, ex))
        return None


def get(name):
    return _find(name, _same)


def rgba(name):
    return _find(name, _rgba)


def rgb(name):
    v = rgba(name)
    return v[:3] if v else (0, 0, 0)


def num(name):
    return _find(name, float)


def pen(name):
    return _find(name, _pen)


def layer(function):
    return rgb("layer." + str(function).lower())


class Font(object):
    def __init__(self, v):
        self.pt, self.px, self.line = float(v["pt"]), float(v["px"]), float(v["line"])
        self.strong = v.get("weight") == "strong"
        self.capitals = bool(v.get("capitals"))


def font(style):
    f = _find("type.style." + style, Font)
    f.families = [str(x) for x in get("type.family")]
    f.face = str(get("type.weight.strong.face" if f.strong else "type.weight.regular.face"))
    return f


def view_font(strong=False):
    """A font name for Rhino's viewport text, which takes a face only as part of the name."""
    fam = str(get("type.family")[0])
    return "{} {}".format(fam, get("type.weight.strong.face")) if strong else fam


_TOKEN = re.compile(r"([MLHVZ])|(-?\d+(?:\.\d+)?)")


def strokes(path):
    """An icon path (absolute M L H V Z) as point lists."""
    out, cur, cmd, nums = [], [], None, []
    x = y = 0.0
    for c, n in _TOKEN.findall(path):
        if c:
            if c == "Z":
                if cur:
                    cur.append(cur[0])
                    x, y = cur[0]
                    out.append(cur)
                    cur = [(x, y)]
            cmd, nums = c, []
            continue
        nums.append(float(n))
        if cmd in ("M", "L") and len(nums) == 2:
            x, y = nums
            if cmd == "M":
                if len(cur) > 1:
                    out.append(cur)
                cur, cmd = [(x, y)], "L"
            else:
                cur.append((x, y))
            nums = []
        elif cmd == "H" and nums:
            x, nums = nums[0], []
            cur.append((x, y))
        elif cmd == "V" and nums:
            y, nums = nums[0], []
            cur.append((x, y))
    if len(cur) > 1:
        out.append(cur)
    if not out:
        raise ValueError("an empty icon path")
    return out


def icon(name):
    return _find("icon.path." + name, strokes)


def luminance(rgb_):
    c = [v / 255.0 for v in rgb_[:3]]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def canvas(background):
    """{"halo", "structure", "selected", "measure"}: (r, g, b) that read on a viewport background."""
    which = "on_light" if luminance(background) > num("canvas.light_view_above_luminance") else "on_dark"
    return dict((k, rgb("canvas.{}.{}".format(which, k))) for k in ("halo", "structure", "selected", "measure"))
