"""Assembly kinds. Each kind module provides:

    DEFAULTS                       default driver params
    make_context(doc, lib, driver_obj, assembly_name, params) -> BuildContext
    build(ctx) -> list[Part]

A kind with HOSTED = True (openings) has no parts of its own: building it builds its host
(host_of(doc, obj)).
"""

from . import cabinet, curtainwall, floor, opening, roof, stair, wall

KINDS = {
    "wall": wall,
    "opening": opening,
    "curtain_wall": curtainwall,
    "floor": floor,
    "roof": roof,
    "stair": stair,
    "cabinet": cabinet,
}


def get(kind):
    mod = KINDS.get(kind)
    if mod is None:
        raise KeyError("Unknown assembly kind '{}'".format(kind))
    return mod
