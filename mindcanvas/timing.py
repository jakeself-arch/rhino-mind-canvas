"""The timing log (MCTiming): how long the main operations take, off by default.

    with timing.span("style edit", "12 walls"):
        ...
    timing.mark("tool start")            # a start that another call ends
    timing.done("tool start", "wall")

Off, a span costs one dictionary lookup. On, every span is kept (the last LIMIT) and written to
mindcanvas_timing.csv in the temp folder (start time, operation, detail, milliseconds), so numbers from a
real model can be sent back. `report()` sums them up: count, median, worst, total.
Plain Python apart from scriptcontext.sticky, which keeps the switch between commands.
"""

import os
import tempfile
import time

STATE_KEY = "mindcanvas.timing"
LIMIT = 5000
FILE = "mindcanvas_timing.csv"

_local = {"on": False, "rows": [], "marks": {}, "path": None}


def _state():
    try:
        import scriptcontext
        st = scriptcontext.sticky.get(STATE_KEY)
        if st is None:
            st = scriptcontext.sticky[STATE_KEY] = _local
        return st
    except Exception:
        return _local


def is_on():
    return bool(_state()["on"])


def default_path():
    return os.path.join(tempfile.gettempdir(), FILE)


def enable(on=True, path=None):
    st = _state()
    st["on"] = bool(on)
    st["marks"] = {}
    if on:
        st["path"] = path or default_path()
        st["rows"] = []
        try:
            with open(st["path"], "w") as f:
                f.write("time,operation,detail,ms\n")
        except (IOError, OSError):
            st["path"] = None
    return st["on"]


def record(name, seconds, detail=""):
    st = _state()
    if not st["on"]:
        return
    ms = round(seconds * 1000.0, 2)
    st["rows"].append((name, str(detail), ms))
    del st["rows"][:-LIMIT]
    if st["path"]:
        try:
            with open(st["path"], "a") as f:
                f.write('{},{},"{}",{}\n'.format(time.strftime("%H:%M:%S"), name, str(detail).replace('"', "'"), ms))
        except (IOError, OSError):
            st["path"] = None


class span(object):
    """Context manager; `detail` can be set inside the block. A failing block is logged too."""

    def __init__(self, name, detail=""):
        self.name, self.detail = name, detail

    def __enter__(self):
        self.t0 = time.perf_counter() if _state()["on"] else None
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.t0 is not None:
            d = self.detail if exc_type is None else "{} (failed)".format(self.detail).strip()
            record(self.name, time.perf_counter() - self.t0, d)
        return False


def mark(name, again=True):
    """again False: a start that is already waiting for its end is kept."""
    st = _state()
    if st["on"] and (again or name not in st["marks"]):
        st["marks"][name] = time.perf_counter()


def done(name, detail=""):
    st = _state()
    t0 = st["marks"].pop(name, None) if st["on"] else None
    if t0 is not None:
        record(name, time.perf_counter() - t0, detail)


def summary(rows=None):
    """[(operation, count, median ms, worst ms, total ms, worst detail)], slowest total first."""
    rows = _state()["rows"] if rows is None else rows
    by = {}
    for name, detail, ms in rows:
        by.setdefault(name, []).append((ms, detail))
    out = []
    for name, xs in by.items():
        xs.sort(key=lambda x: x[0])
        n = len(xs)
        med = xs[n // 2][0] if n % 2 else 0.5 * (xs[n // 2 - 1][0] + xs[n // 2][0])
        out.append((name, n, round(med, 1), round(xs[-1][0], 1), round(sum(x[0] for x in xs), 1), xs[-1][1]))
    return sorted(out, key=lambda r: -r[4])


def report():
    """Lines for the command history."""
    rows = summary()
    if not rows:
        return ["No timings yet. Turn the log on (MCTiming), work for a minute, then run MCTiming > Report."]
    out = ["{:<28}{:>6}{:>12}{:>12}{:>12}  slowest".format("operation", "count", "median ms", "worst ms", "total ms")]
    for name, n, med, worst, total, detail in rows:
        out.append("{:<28}{:>6}{:>12}{:>12}{:>12}  {}".format(name[:27], n, med, worst, total, detail))
    if _state()["path"]:
        out.append("Every measurement: " + _state()["path"])
    return out
