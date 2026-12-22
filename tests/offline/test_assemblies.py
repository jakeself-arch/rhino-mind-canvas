"""Floors, roofs, curtain walls and stairs are still made of what they were made of: every case of assembly_cases.py is
built and compared with its record in tests/offline/golden (volumes, lengths, areas, number of pieces, and which material
fills each of 1,500 points in it). How the pieces are shared out over objects may change; what is there may not.
Plain Python 3: python tests/offline/test_assemblies.py [roofs | floors | curtain_walls | stairs]
A change that is meant to show in the record: ... test_assemblies.py --write roofs, and say in the commit what changed."""
import json
import multiprocessing
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
GOLDEN = os.path.join(HERE, "golden")


def path(name):
    return os.path.join(GOLDEN, name + ".json")


def compare(was, now):
    """What is different, in words."""
    out = []
    if any(abs(a - b) > 2e-4 for a, b in zip(was["box"], now["box"])):
        out.append("its box was {}, is {}".format(was["box"], now["box"]))
    a, b = was["tally"], now["tally"]
    for k in sorted(set(a) | set(b)):
        if k not in a or k not in b:
            out.append("{}: {}".format(k, "new" if k in b else "gone"))
            continue
        for what, x, y in zip(("pieces", "cubic inches", "inches long", "square inches"), a[k], b[k]):
            if abs(x - y) > (0 if what == "pieces" else max(0.05, 2e-5 * abs(x))):
                out.append("{}: {} {}, was {}".format(k, y, what, x))
    name = lambda r, c: "nothing" if c == "." else r["materials"]["ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789".index(c)]
    diff = [(i, name(was, x), name(now, y)) for i, (x, y) in enumerate(zip(was["samples"], now["samples"])) if name(was, x) != name(now, y)]
    if diff:
        out.append("{} of {} points hold something else, first: point {} was {}, is {}".format(len(diff), len(was["samples"]), *diff[0]))
    if was["warnings"] != now["warnings"]:
        out.append("warnings were {}, are {}".format(was["warnings"], now["warnings"]))
    return out


def run(name):
    import assembly_cases as ac
    import partsdoc as pd
    doc, lib = pd.install()
    out = {}
    for k, c in ac.ALL[name]().items():
        kind, assembly, line, prm, closed = c
        b = pd.Built(doc, lib, pd.driver(doc, kind, assembly, line, closed=closed, **prm))
        out[k] = dict(b.record(), made=b.made)
    return name, out


def main(args):
    import assembly_cases as ac
    write = "--write" in args
    names = [a for a in args if a in ac.ALL] or list(ac.ALL)
    with multiprocessing.get_context("spawn").Pool(min(len(names), os.cpu_count() or 1)) as pool:
        got = dict(pool.map(run, names, 1))
    bad = 0
    for name in names:
        made = dict((k, v.pop("made")) for k, v in got[name].items())
        if write:
            with open(path(name), "w") as f:
                rows = ["  {}: {}".format(json.dumps(k), json.dumps(v, sort_keys=True)) for k, v in got[name].items()]
                f.write("{\n" + ",\n".join(rows) + "\n}\n")
            continue
        with open(path(name)) as f:
            was = json.load(f)
        assert set(was) == set(got[name]), "the cases of {} and their record differ".format(name)
        for k, now in got[name].items():
            for line in compare(was[k], now):
                bad += 1
                print("{} / {}: {}".format(name, k, line))
        print("{}: {} cases, {} objects, {} solids made, {} trims".format(
            name, len(made), sum(m["objects"] for m in made.values()), sum(m.get("solid", 0) for m in made.values()),
            sum(m.get("trim", 0) for m in made.values())))
    assert not bad, "{} differences".format(bad)
    print("OK")


if __name__ == "__main__":
    main(sys.argv[1:])
