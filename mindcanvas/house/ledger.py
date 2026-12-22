"""What MCHouse made in a file, and so what it may touch when it runs again. Plain Python.

The ledger is saved in the file (document text mindcanvas / house):
    {"version": 1, "choices": {...}, "made": {"layer:Site": {"want": <what was asked>, "got": <how it read back>}}}

step() says what to do with one thing. A thing is the starter's as long as it still reads the way the starter left
it; anything else is the user's, and stays as it is. Something the user deleted stays deleted (until Restore).
"""

import json

ADD, UPDATE, KEEP, YOURS, GONE = "add", "update", "keep", "yours", "gone"
VERSION = 1


def same(a, b, tol=1e-3):
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= tol * max(1.0, abs(a), abs(b)) if max(abs(a), abs(b)) > 1000 else abs(a - b) <= tol
    if isinstance(a, dict) and isinstance(b, dict):
        return sorted(a) == sorted(b) and all(same(a[k], b[k], tol) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same(x, y, tol) for x, y in zip(a, b))
    return a == b


class Ledger(object):
    def __init__(self, raw=None):
        self.made, self.choices, self.new = {}, {}, True
        try:
            d = json.loads(raw) if isinstance(raw, str) and raw else {}
            if isinstance(d, dict) and isinstance(d.get("made"), dict):
                self.made, self.new = d["made"], False
                self.choices = d["choices"] if isinstance(d.get("choices"), dict) else {}
        except ValueError:
            pass                        # unreadable: everything in the file counts as the user's

    def text(self):
        return json.dumps({"version": VERSION, "choices": self.choices, "made": self.made}, sort_keys=True)

    def step(self, key, want, have, restore=False):
        """have: how the thing reads in the file now (None: it isn't there)."""
        rec = self.made.get(key)
        if have is None:
            return ADD if rec is None or restore else GONE
        if rec is None or not same(have, rec.get("got")):
            return YOURS
        return KEEP if same(want, rec.get("want")) else UPDATE

    def ours(self, key, have):
        rec = self.made.get(key)
        return rec is not None and have is not None and same(have, rec.get("got"))

    def note(self, key, want, got):
        self.made[key] = {"want": want, "got": got}

    def forget(self, key):
        self.made.pop(key, None)

    def leftovers(self, prefix, wanted):
        """Names of one sort that were made before and are no longer in the list."""
        return [k[len(prefix):] for k in sorted(self.made) if k.startswith(prefix) and k[len(prefix):] not in wanted]
