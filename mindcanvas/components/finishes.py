"""Siding patterns and trim styles on a wall's faces (mindcanvas/finishes; MCSiding, MCTrim).

These are extras of a wall (params["extras"]), not layers. `siding_backing` is what the wall's own
cladding becomes while siding replaces it: it builds nothing, and counts as an empty layer afterwards.
"""

from .base import Component, register


class _Finish(Component):
    def build(self, ctx, band):
        from ..finishes import build
        if getattr(ctx, "finishes", None) is None:
            return []
        return build.from_spec(ctx, band.spec)


@register
class Siding(_Finish):
    name = "siding"


@register
class TrimSet(_Finish):
    name = "trimset"


@register
class SidingBacking(Component):
    name = "siding_backing"

    def build(self, ctx, band):
        band.component = "void"        # the infill under a roof leaves empty layers out
        return []
