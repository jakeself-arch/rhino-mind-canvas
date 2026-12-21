"""How wide a text is, for wrapping table cells and telling whether two texts overlap. No Rhino.

Widths of Arial in 1/1000 of its em; a text height in Rhino is the height of a capital, 0.716 em."""

FONT = "Arial"
CAP = 0.716
LINE = 1.6               # line spacing, in text heights

_W = {}
for chars, w in ((" ,./:;!'|\\Iijlft", None), ("abdeghnopqu0123456789$#?_L", 556), ("cksvxyzJ", 500), ("mM", 833), ("W", 944),
                 ("w", 722), ("ABEKPSVXY&", 667), ("CDHNRU", 722), ("FTZ", 611), ("GOQ", 778), ("+=<>~", 584),
                 ('"', 355), ("()-r", 333), ("%", 889), ("*", 389), ("@", 1015)):
    for c in chars:
        _W[c] = w
_W.update({" ": 278, ",": 278, ".": 278, "/": 278, ":": 278, ";": 278, "!": 278, "'": 191, "|": 260, "\\": 278, "I": 278,
           "i": 222, "j": 222, "l": 222, "f": 278, "t": 278})


def width(text, height):
    """The widest line of a text whose capitals are `height` high."""
    return max(sum(_W.get(c, 600) for c in line) for line in (text or "").split("\n")) / 1000.0 / CAP * height


def wrap(text, height, room):
    """Lines no wider than room, broken at spaces (a single word may stick out)."""
    out = []
    for para in str(text or "").split("\n"):
        line = ""
        for word in para.split():
            trial = (line + " " + word) if line else word
            if line and width(trial, height) > room:
                out.append(line)
                line = word
            else:
                line = trial
        out.append(line)
    return out


def size(text, height):
    n = (text or "").count("\n") + 1
    return width(text, height), height * (1 + LINE * (n - 1))
