"""Where a window or door stops while it is dragged along its wall. Pure Python in inches: tests/offline/test_sliding.py.

    Track(walls, wall, others)            the wall it slides on and the windows and doors beside it
    Track.at(station, half, z0, z1, fine) -> Stop

A Stop snaps to whole inches from the nearer side (fine: 1/8"), catches the middle between the walls beside it, and
never overlaps another opening or runs out of the wall.
"""

from . import runs, units

STEP = 1.0
FINE = 0.125
MIDDLE = 3.0            # this close to the middle it sits in the middle
APART = 3.0             # what openings.core.resolve wants between two rough openings


class Stop(object):
    """station: along the wall's line as drawn; before / after: clear distance to the next wall face or end on each
    side (None on a curved wall); middle: it sits in the middle; blocked: why it can't be here, or None."""

    def __init__(self, station, before=None, after=None, middle=False, blocked=None):
        self.station, self.before, self.after = station, before, after
        self.middle, self.blocked = middle, blocked

    def text(self):
        if self.blocked:
            return self.blocked
        if self.before is None:
            return "At {}".format(units.format_inches(self.station))
        gaps = "{}  |  {}".format(units.format_inches(self.before), units.format_inches(self.after))
        return gaps + ("  middle" if self.middle else "")


class Track(object):
    """others: [(station, half width, bottom, top)] of the other openings of the wall."""

    def __init__(self, walls, wall, others=(), length=None):
        self.walls, self.wall, self.others = walls, wall, list(others)
        self.length = length        # of a curved wall's line

    def _free(self, s, half, z0, z1):
        """The stretch around s that no other opening takes: [lo, hi] for the center."""
        lo, hi = float("-inf"), float("inf")
        for st, h, a, b in self.others:
            if a < z1 and b > z0:
                room = half + h + APART
                if st <= s:
                    lo = max(lo, st + room)
                else:
                    hi = min(hi, st - room)
        return lo, hi

    def at(self, station, half, z0=0.0, z1=1e9, fine=False):
        step = FINE if fine else STEP
        if self.wall.curved:
            lo, hi, before = half, self.length - half, 0.0
            s = min(max(station, 0.0), self.length)
        else:
            i, s, before = runs.segment_at(self.wall.pts, station)
            run = self.wall.run(i)
            a, b = runs.opening_dims(self.walls, run, s, half)
            lo, hi = s - a.value, s + b.value               # the center can go from here to here
        ends = (lo - half, hi + half)
        if hi < lo:
            return Stop(before + s, blocked="It is wider than this piece of wall")
        s = min(max(s, lo), hi)
        a, b = self._free(before + s, half, z0, z1)         # the side of its neighbors the mouse is on
        middle = False
        if not self.wall.curved and not fine and abs(s - 0.5 * (lo + hi)) <= MIDDLE:
            s, middle = 0.5 * (lo + hi), True
        elif s - lo <= hi - s:
            s = min(lo + round((s - lo) / step) * step, hi)
        else:
            s = max(hi - round((hi - s) / step) * step, lo)
        t = min(max(s, a - before), b - before)
        if a > b or not lo - 1e-9 <= t <= hi + 1e-9:
            return Stop(before + s, blocked="Another window or door is in the way")
        middle = middle and abs(t - s) < 1e-9
        if self.wall.curved:
            return Stop(before + t)
        return Stop(before + t, t - half - ends[0], ends[1] - t - half, middle)
