"""Metal deck and its concrete on any outline, in a Rhino whose Boolean operations fail (0.2.0-test.19 on Rhino 8.38 could not
trim the deck of an outline without right angles, built plain slabs and lost the topping).
Plain Python 3: python tests/offline/test_deck.py"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import assembly_cases as ac
import partsdoc as pd
from test_assemblies import compare

doc, lib = pd.install()
from mindcanvas import hgeo
from mindcanvas.floors import build as fb

G = hgeo.G
DECK = 'Floor - Concrete on Metal Deck / 10" Metal Joists'
real = G.Brep.CreateBooleanIntersection


def refuse(*a):
    return None


def record(line):
    b = pd.Built(doc, lib, pd.driver(doc, "floor", DECK, line, closed=True))
    return b.record()


def deck_of(rec):
    return dict((k, v) for k, v in rec["tally"].items() if k.startswith("deck"))


with open(os.path.join(HERE, "golden", "floors.json")) as f:
    golden = json.load(f)
G.Brep.CreateBooleanIntersection = staticmethod(refuse)
try:
    for what, line in (("skew", ac.SKEW), ("L", ac.ELL), ("turned", ac.TURNED), ("box", ac.BOX)):
        bad = compare(golden["deck, " + what], record(line))
        assert not bad, (what, bad)

    # -- outlines nobody recorded: as much steel and concrete as the outline has room for ------------------------------------------
    U = [(0, 0), (30, 0), (30, 20), (22, 20), (22, 8.3), (9.1, 8.3), (9.1, 20), (0, 20)]
    TRIANGLE = [(0, 0), (22, 1), (7, 17)]
    ON_RIBS = [(0, 0), (30, 0), (30, 20), (18, 20), (18, 10), (12, 10), (12, 20), (0, 20)]      # sides right where a rib starts
    for what, line in (("U", U), ("notch", ac.NOTCH), ("triangle", TRIANGLE), ("on the ribs", ON_RIBS), ("clockwise", U[::-1])):
        now = record(line)
        assert not [w for w in now["warnings"] if "eck" in w], (what, now["warnings"])
        flat = abs(hgeo.area([(x * 12, y * 12) for x, y in line]))
        steel, fill = (now["tally"][k] for k in ("deck | Metal Deck", "deck_fill | Concrete"))
        total = (steel[1] + fill[1]) / flat
        was = golden["deck, box"]["tally"]
        same = (was["deck | Metal Deck"][1] + was["deck_fill | Concrete"][1]) / 86400.0
        assert abs(total / same - 1) < 0.02, (what, total, same)

    # -- a deck that really can't be shaped is slabs, with the topping that is poured with it --------------------------------------
    over = fb.hgeo.band_over
    fb.hgeo.band_over = lambda *a: None
    try:
        now = record(ac.SKEW)
    finally:
        fb.hgeo.band_over = over
    assert any("built as slabs" in w for w in now["warnings"])
    assert now["box"] == golden["deck, skew"]["box"], "the topping is there"
finally:
    G.Brep.CreateBooleanIntersection = staticmethod(real)
print("OK")
