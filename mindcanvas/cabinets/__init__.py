"""Cabinets: one line along a wall = a run of cabinets, laid out equally.

    catalog.py   what a run can be (kitchen, base, wall, tall, vanity, island, bookcase, shelves, bench), what a
                 cabinet can be (doors, drawers, sink base, pantry, appliance opening ...), sizes
    style.py     what a style holds (door look, overlay, hardware, materials, toe, counter), detach
    layout.py    the run divided into cabinets: pieces with a fixed width keep it, the rest share
                 what is left equally; corners, window gaps
    shapes.py    each cabinet as light solids (boxes, prisms, cylinders) per material
    shelving.py  open shelves: floating, on brackets, hanging, in a metal frame, cubbies, plate rack ...
    pieces.py    edits of a run (type, width, hold, equalize): params in, params out
    pick.py      which cabinet a click means
    dims.py      dimension strings of a run (plan / elevation)
    elevation.py the drawn elevation of the cabinet window: layout, hit tests, edits, undo
    look.py      its colors and fonts, from the design guide when the plugin has it
    fixtures.py  where later tools attach appliances, sinks and tile to a run
    build.py     solids -> block instances (Rhino)
    edit.py      changes to runs and styles in the model (Rhino)

Everything but build.py and edit.py is plain Python in inches, tested without Rhino
(tests/offline/test_cabinets.py). The kind lives in mindcanvas/kinds/cabinet.py.
"""
