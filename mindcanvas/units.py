"""Imperial length parsing and inch -> model-unit conversion.

Library files store lengths in inches. Any length may be written as a number
(inches) or a string: "5.5", "3-5/8", "3 5/8", "5/8\"", "10'", "1'-6\"", "10' 6 1/2\"".
"""

import re

import Rhino

_FRACTION = re.compile(r"^\s*(?:(\d+(?:\.\d+)?)\s*[- ]\s*)?(\d+)\s*/\s*(\d+)\s*$")


def _parse_inches(s):
    s = s.strip().strip('"').strip()
    if not s:
        return 0.0
    m = _FRACTION.match(s)
    if m:
        whole = float(m.group(1)) if m.group(1) else 0.0
        return whole + float(m.group(2)) / float(m.group(3))
    return float(s)


def parse_length(value):
    """Return a length in inches from a number or an imperial string."""
    if value is None:
        raise ValueError("length is None")
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip().replace("″", '"').replace("′", "'")
    s = s.replace("”", '"').replace("’", "'")
    sign = 1.0
    if s.startswith("-"):
        sign, s = -1.0, s[1:]
    if "'" in s:
        feet, rest = s.split("'", 1)
        rest = rest.strip().lstrip("-").strip()
        return sign * (float(feet) * 12.0 + (_parse_inches(rest) if rest else 0.0))
    return sign * _parse_inches(s)


# -- typed distances (temporary dimensions, length boxes) -------------------------------------
_NUM = r"\d+(?:\.\d*)?|\.\d+"
_INCHES = r"(?:(?P<i>{n})(?:[\s-]+(?P<n>\d+)\s*/\s*(?P<d>\d+))?|(?P<n2>\d+)\s*/\s*(?P<d2>\d+))".format(n=_NUM)
_FEET_IN = re.compile(r"^(?P<f>{n})\s*(?:'|ft\b|feet\b)\s*(?:-?\s*{i}\s*(?:\"|in\b)?)?$".format(n=_NUM, i=_INCHES), re.I)
_IN_ONLY = re.compile(r"^{i}\s*(?:\"|in\b|inches\b)$".format(i=_INCHES), re.I)
_FT_SP_IN = re.compile(r"^(?P<f>\d+)\s+(?P<i>{n})(?:[\s-]+(?P<n>\d+)\s*/\s*(?P<d>\d+))?$".format(n=_NUM))
_PLAIN = re.compile(r"^({n})$".format(n=_NUM))
_METRIC = re.compile(r"^({n})\s*(mm|cm|m)$".format(n=_NUM), re.I)
_MM = {"mm": 1.0, "cm": 10.0, "m": 1000.0}
MAX_TYPED_IN = 12.0 * 10000
TYPED_HINT = "Try a distance like 12' 6\", 12 6 or 150\"."


def _inch_part(m):
    g = m.groupdict()
    out = float(g["i"]) if g.get("i") else 0.0
    for n, d in (("n", "d"), ("n2", "d2")):
        if g.get(n):
            if float(g[d]) == 0:
                raise ValueError(TYPED_HINT)
            out += float(g[n]) / float(g[d])
    return out


def parse_typed(text):
    """A distance typed by a person, in inches: 12' 6" | 12'-6 1/2 | 12 6 (feet inches) | 12 (feet) |
    150" | 5-1/2" | 3.5m | 300 mm. Raises ValueError with a hint for anything else (also for
    negative, empty or absurd values), so a typo never moves a wall. A bare number is FEET here;
    parse_length (library files, the inspector) reads it as inches."""
    s = str("" if text is None else text).strip()
    for a, b in (("\u2032", "'"), ("\u2019", "'"), ("\u2018", "'"), ("\u2033", '"'), ("\u201d", '"'), ("\u201c", '"'),
                 ("''", '"'), ("\u00bd", " 1/2"), ("\u00bc", " 1/4"), ("\u00be", " 3/4")):
        s = s.replace(a, b)
    s = re.sub(r"\s+", " ", s).strip()
    v = None
    m = _FEET_IN.match(s) or _FT_SP_IN.match(s)
    if m:
        v = float(m.group("f")) * 12.0 + _inch_part(m)
    elif _IN_ONLY.match(s):
        v = _inch_part(_IN_ONLY.match(s))
    elif _PLAIN.match(s):
        v = float(s) * 12.0
    elif _METRIC.match(s):
        m = _METRIC.match(s)
        v = float(m.group(1)) * _MM[m.group(2).lower()] / 25.4
    if v is None or not 0.0 <= v <= MAX_TYPED_IN:
        raise ValueError(TYPED_HINT)
    return v


def inch_scale(doc):
    """Multiplier converting inches to the document's model units."""
    return Rhino.RhinoMath.UnitScale(Rhino.UnitSystem.Inches, doc.ModelUnitSystem)


def to_model(doc, value):
    return parse_length(value) * inch_scale(doc)


def to_inches(doc, model_value):
    return model_value / inch_scale(doc)


def format_inches(inches, denominator=16):
    """3.625 -> '3-5/8"', 30.5 -> '2\\'-6 1/2"'."""
    neg = inches < 0
    inches = abs(inches)
    n = int(round(inches * denominator))
    whole, num = divmod(n, denominator)
    den = denominator
    while num and num % 2 == 0:
        num //= 2
        den //= 2
    feet, whole_in = divmod(whole, 12) if whole >= 12 else (0, whole)
    frac = "{}/{}".format(num, den) if num else ""
    if feet:
        inch_part = "{}{}".format(whole_in, " " + frac if frac else "")
        out = "{}'-{}\"".format(feet, inch_part)
    elif whole_in and frac:
        out = '{}-{}"'.format(whole_in, frac)
    elif frac:
        out = '{}"'.format(frac)
    else:
        out = '{}"'.format(whole_in)
    return "-" + out if neg else out
