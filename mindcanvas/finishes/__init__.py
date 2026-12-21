"""Finishes: siding patterns and trim styles on wall faces (MCSiding, MCTrim).

    styles.py     style records (library/finishes/*.json): defaults, checks, the model's own
    patterns.py   siding style -> board layout (pure Python)
    field.py      a wall face with holes -> one light closed mesh of the pattern (pure Python)
    trimplan.py   trim style -> base, casings, corners, crown, their holes in the siding (pure Python)
    solids.py     trim members: a profile between two (mitered) ends (pure Python)
    face.py       a wall's BuildContext -> its faces: path, corners, openings, gable tops
    build.py      faces + styles -> Parts
    edit.py       apply / pick / detach / edit a style everywhere, rebuilding only the finishes
    picture.py    style swatches as plain lines and polygons
    preview.py    the pattern under the mouse in MCSiding / MCTrim

Everything pure works in INCHES. On a wall face u runs left to right as you look at it, z is up
and y comes out of the wall toward you (y = 0: the surface the finish is fixed to).
"""
