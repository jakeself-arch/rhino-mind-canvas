"""MCDrawRoof (RF): click inside the walls that carry the roof and it sits on top of them, or pick corners (it
then sits at the height of the last roof). The roof's planes show under the mouse before you click. Options: Style, Corners, SelectCurves (MCRoof). Shape, pitch and overhang
come from the style; change them in the Properties panel."""

import scriptcontext

from . import drawarea, roof


def _last():
    return float((scriptcontext.sticky.get(roof.STICKY) or {}).get("base_offset", 108.0))


def params(base, top):
    if base is None:
        return {"base_offset": _last()}
    st = dict(scriptcontext.sticky.get(roof.STICKY) or {})
    st["base_offset"] = round(top - base, 4)
    scriptcontext.sticky[roof.STICKY] = st
    return {"base_offset": st["base_offset"]}


def shown(doc, lib, name, pts, z):
    """The planes of the roof a click makes: on the walls (z = their top), else as high as the last roof."""
    from .. import units
    from ..roofs import lines
    s = units.inch_scale(doc)
    if z is None:
        z = pts[0].Z + _last() * s
    try:
        plan = lines.of_style(lib, name, {}, [(p.X, p.Y) for p in pts[:-1]], z, s, doc.ModelAbsoluteTolerance)
        return plan.lines(), plan.text()
    except (ValueError, ZeroDivisionError):            # not an outline yet
        return [], ""


def run():
    return drawarea.run("roof", "roof", params, roof.run, rooms=False, shown=shown)
