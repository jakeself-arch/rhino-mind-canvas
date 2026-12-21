"""One drawing of the set, as plain data. No Rhino.

A drawing looks along -Z of its own frame: `origin` + `x` (right on paper) + `y` (up on paper), all in model
units. A cut drawing cuts at the frame's plane and shows what is beyond it, `depth` deep (0 = everything).
`crop` is the part that is shown, (u0, v0, u1, v1) along x and y from the origin.

Its linework lies flat in the model at full size, with the frame's origin at `board`: the model point p is
drawn at board + (u, v). So a dimension placed on it, by hand, reads the real length, and a drawing that is
refreshed never moves. The layout shows it through an ordinary Rhino detail.
"""

import json
import uuid

KINDS = ("plan", "roof_plan", "elevation", "section", "detail", "interior", "table")
CUT = ("plan", "section", "interior")            # details follow the drawing they enlarge
LABEL = {"plan": "Plan", "roof_plan": "Roof plan", "elevation": "Elevation", "section": "Section",
         "detail": "Detail", "interior": "Interior elevation", "table": "Schedule"}


def new_id():
    return uuid.uuid4().hex[:10]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


class Drawing(object):
    """id        stays the same for the drawing's whole life; callouts point at it
    source    where its frame comes from, read again at every refresh:
                {"type": "level", "z": 0.0}                     plan at a level
                {"type": "roof"}                                roof plan
                {"type": "side", "side": "N"}                   exterior elevation
                {"type": "line", "id": "<curve id>"}            section / interior elevation along a line
                {"type": "clip", "name": "Section - A"}         a cut plane of MCView or MCSectionCut
                {"type": "region", "of": "<drawing id>"}        detail: part of another drawing
                {"type": "table", "table": "door", "part": 0}   schedule
    auto      crop follows the model (False once it was set by hand)
    tags      {kind: True | False}: which tags it carries (missing = the kind's own default)
    """

    FIELDS = ("id", "kind", "title", "scale", "origin", "x", "y", "crop", "auto", "cut", "depth", "source", "board",
              "tags", "height")

    def __init__(self, **kw):
        self.id = kw.get("id") or new_id()
        self.kind = kw.get("kind", "plan")
        self.title = kw.get("title", "")
        self.scale = float(kw.get("scale", 48))
        self.origin = tuple(kw.get("origin", (0.0, 0.0, 0.0)))
        self.x = tuple(kw.get("x", (1.0, 0.0, 0.0)))
        self.y = tuple(kw.get("y", (0.0, 1.0, 0.0)))
        self.crop = tuple(kw.get("crop", (0.0, 0.0, 1.0, 1.0)))
        self.auto = bool(kw.get("auto", True))
        self.cut = bool(kw.get("cut", self.kind in CUT))
        self.depth = float(kw.get("depth", 0.0))
        self.source = dict(kw.get("source") or {})
        self.board = tuple(kw.get("board", (0.0, 0.0, 0.0)))
        self.tags = dict(kw.get("tags") or {})
        self.height = kw.get("height")            # plans: cut height above the level, inches

    def __repr__(self):
        return "<Drawing {} {} '{}' 1:{:g}>".format(self.id, self.kind, self.title, self.scale)

    @property
    def z(self):
        """Toward the viewer."""
        return _cross(self.x, self.y)

    @property
    def table(self):
        return self.kind == "table"

    def local(self, p):
        """(u, v, w) of a model point: along x, along y, toward the viewer."""
        d = _sub(p, self.origin)
        return _dot(d, self.x), _dot(d, self.y), _dot(d, self.z)

    def world(self, u, v, w=0.0):
        z = self.z
        return tuple(self.origin[i] + self.x[i] * u + self.y[i] * v + z[i] * w for i in range(3))

    def on_board(self, u, v):
        return (self.board[0] + u, self.board[1] + v, self.board[2])

    def off_board(self, p):
        return p[0] - self.board[0], p[1] - self.board[1]

    def board_crop(self):
        """The crop on the board: (x0, y0, x1, y1)."""
        c = self.crop
        return (self.board[0] + c[0], self.board[1] + c[1], self.board[0] + c[2], self.board[1] + c[3])

    def size(self):
        return self.crop[2] - self.crop[0], self.crop[3] - self.crop[1]

    def shows(self, box):
        """Is a model box (corner points) in the drawing: inside the crop, not wholly on the cut-away side,
        not beyond the depth."""
        us, vs, ws = zip(*[self.local(p) for p in box])
        c = self.crop
        if max(us) < c[0] or min(us) > c[2] or max(vs) < c[1] or min(vs) > c[3]:
            return False
        if self.cut and min(ws) >= 0:
            return False
        return not (self.depth > 0 and max(ws) < -self.depth)

    # -- saved form ---------------------------------------------------------------------------------
    def to_json(self):
        d = dict((k, getattr(self, k)) for k in self.FIELDS)
        return json.dumps(d, sort_keys=True)

    @classmethod
    def from_json(cls, text):
        d = json.loads(text)
        return cls(**dict((k, v) for k, v in d.items() if k in cls.FIELDS))

    def view_key(self):
        """Everything of the definition that changes the linework (not its title or its place)."""
        r = lambda t: [round(v, 6) for v in t]
        return json.dumps([self.kind, self.scale, r(self.origin), r(self.x), r(self.y), r(self.crop), self.cut,
                           round(self.depth, 6)])
