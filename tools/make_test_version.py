"""Merge the builds that wait for a test into the branch the updater calls "Test version".

    python tools/make_test_version.py                 try it: merge, number, test. Nothing leaves this computer
    python tools/make_test_version.py --push          the same, then push the branch: MCGetUpdates offers it from then on
    python tools/make_test_version.py --add claude/porches "Porches and decks" --pull 21 --test tests/test_porches.py
                                      --news "PO draws a porch on a floor edge."      one more part, for good
                                      --before claude/house-starter    its place in the list, which is also the order in MCTest
                                      --at 9d9a541                     only up to this commit, while the branch goes on. It stays there until
                                                                       the part is added again

What it is made of stands in tools/test_version.json (of the test version, once there is one). The branches themselves
and main are only read. It works in a folder of its own, so the project folder can hold unsaved work. When two builds
change the same lines it stops and says where: fix the files there, `git add` and `git commit`, then run it again with
--work <that folder>. The fix stays in the branch's history, so it is made once.

Taking a part out again needs a fresh start: remove it from test_version.json and run with --fresh. --skip BRANCH leaves a part as it is while someone works on it.
To change what the window says about a part, --add it again with the new lines.
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = "tools/test_version.json"


def git(folder, *args, **kw):
    p = subprocess.run(["git", "-C", folder] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.stdout.decode("utf-8", "replace").strip()
    if p.returncode and not kw.get("may_fail"):
        sys.exit("git {} failed:\n{}".format(" ".join(args), out))
    return out if not kw.get("may_fail") else (p.returncode == 0, out)


def read(folder, name):
    try:
        with open(os.path.join(folder, *name.split("/")), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def write(folder, name, s):
    with open(os.path.join(folder, *name.split("/")), "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def load(name):
    """A module by its file (never from the folder this script is in)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("test_version_updater", name)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def number(version, last):
    """0.2.0 after 0.2.0-test.3 -> 0.2.0-test.4; a new main number starts at 1 again."""
    base = version.split("-")[0]
    m = re.match(re.escape(base) + r"-test\.(\d+)$", last or "")
    return "{}-test.{}".format(base, int(m.group(1)) + 1 if m else 1)


def tell_news(text, parts, parse):
    """WHATS_NEW.txt in order: what a part says in test_version.json takes the place of its section, a new one goes on top."""
    out = []
    for title, lines in parse(text):            # merging can leave a heading twice, or the lines of two builds without a gap
        there = [x for x in out if x[0] == title]
        if there:
            there[0][1].extend(s for s in lines if s not in there[0][1])
        else:
            out.append((title, list(lines)))
    for p in parts:
        if p.get("news"):
            there = [i for i, x in enumerate(out) if x[0] == p["title"]]
            out[there[0] if there else 0:there[0] + 1 if there else 0] = [(p["title"], p["news"])]
    return "\n".join("{}\n{}\n".format(t, "\n".join("- " + x for x in lines)) for t, lines in out)


def merge(work, ref, title):
    if git(work, "merge-base", "--is-ancestor", ref, "HEAD", may_fail=True)[0]:
        return False
    ok, out = git(work, "merge", "--no-ff", "-m", "Test version: " + title, ref, may_fail=True)
    if not ok:
        files = git(work, "diff", "--name-only", "--diff-filter=U").split("\n")
        if files == ["version.json"]:                               # the number is made below
            git(work, "checkout", "--theirs", "version.json")
            git(work, "add", "version.json")
            git(work, "commit", "--no-edit")
        else:
            sys.exit("{} changes the same lines as a part before it:\n  {}\n{}\nFix them in\n  {}\nthen git add, git commit, and run this again "
                     "with --work \"{}\"".format(title, "\n  ".join(files), out, work, work))
    print("merged {}".format(title))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--work")
    ap.add_argument("--remote", default="origin")
    ap.add_argument("--add", nargs=2, metavar=("BRANCH", "TITLE"))
    ap.add_argument("--pull", type=int)
    ap.add_argument("--test")
    ap.add_argument("--before", metavar="BRANCH")
    ap.add_argument("--at", metavar="COMMIT")
    ap.add_argument("--skip", action="append", default=[], metavar="BRANCH")
    ap.add_argument("--news", action="append", default=[])
    a = ap.parse_args()

    git(ROOT, "fetch", "-q", a.remote)
    here = json.loads(read(ROOT, CONFIG))
    branch = here["branch"]
    old = "{}/{}".format(a.remote, branch)
    exists = git(ROOT, "rev-parse", "-q", "--verify", old, may_fail=True)[0]
    start = old if exists and not a.fresh else "{}/{}".format(a.remote, here["base"])
    work = a.work
    if work is None:
        work = os.path.join(tempfile.mkdtemp(prefix="test-version-"), "plugin")
        git(ROOT, "worktree", "add", "-q", "--detach", work, start)
    elif git(work, "status", "--porcelain"):
        sys.exit("There are files in {} that are not committed yet.".format(work))
    config = json.loads(read(work, CONFIG) or read(ROOT, CONFIG)) if not a.fresh else here
    if a.add:
        config["parts"] = [p for p in config["parts"] if p["branch"] != a.add[0]]
        at = None
        if a.at:
            at = git(ROOT, "rev-parse", "-q", "--verify", a.at + "^{commit}", may_fail=True)[1]
            if not at or not git(ROOT, "merge-base", "--is-ancestor", at, "{}/{}".format(a.remote, a.add[0]), may_fail=True)[0]:
                sys.exit("{} is not a commit of {}.".format(a.at, a.add[0]))
        part = {"title": a.add[1], "branch": a.add[0], "at": at, "pull": a.pull, "test": a.test, "news": a.news}
        at = [i for i, p in enumerate(config["parts"]) if p["branch"] == a.before]
        config["parts"].insert(at[0] if at else len(config["parts"]), dict((k, v) for k, v in part.items() if v))
    last = json.loads(git(ROOT, "show", old + ":version.json"))["version"] if exists else None
    merge(work, "{}/{}".format(a.remote, config["base"]), "main")
    for p in config["parts"]:
        ref = "{}/{}".format(a.remote, p["branch"])
        if p["branch"] in a.skip:
            print("{} stays as it is".format(p["title"]))
        elif git(ROOT, "rev-parse", "-q", "--verify", ref, may_fail=True)[0]:
            merge(work, p.get("at") or ref, p["title"])
        else:
            print("{}: the branch {} is gone, so it was merged into main or dropped".format(p["title"], p["branch"]))
    if exists and not a.add and git(work, "rev-parse", "HEAD") == git(ROOT, "rev-parse", old):
        print("{} already has everything.".format(last))
        return

    sys.dont_write_bytecode = True
    version = number(json.loads(read(work, "version.json"))["version"], last)
    made = [{"title": p["title"], "branch": p["branch"], "pull": p.get("pull"),
             "commit": git(work, "merge-base", "HEAD", "{}/{}".format(a.remote, p["branch"]), may_fail=True)[1][:10]} for p in config["parts"]]
    write(work, "version.json", json.dumps({"version": version, "made": datetime.date.today().isoformat(), "parts": made}, indent=2) + "\n")
    write(work, CONFIG, json.dumps(config, indent=2) + "\n")
    updater = load(os.path.join(work, "mindcanvas", "updater.py"))
    theirs = [p["test"] for p in config["parts"] if p.get("test")]
    tests = [t for t in read(work, "tests/in_rhino.txt").split("\n") if t not in theirs] + theirs
    write(work, "WHATS_NEW.txt", tell_news(read(work, "WHATS_NEW.txt"), config["parts"], updater.parse_news))
    write(work, "tests/in_rhino.txt", "\n".join(t for i, t in enumerate(tests) if t and t not in tests[:i]) + "\n")

    print("testing {}".format(version))
    updater.check(work)        # what the updater asks of a version
    p = subprocess.run([sys.executable, os.path.join(work, "tests", "offline", "run_all.py")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(p.stdout.decode("utf-8", "replace").strip())
    if p.returncode:
        sys.exit("Not pushed: a test failed. The merged files are in {}".format(work))
    git(work, "add", "-A")
    git(work, "commit", "-q", "-m", "Test version {}".format(version))
    if a.push:
        git(work, "push", *(["--force"] if a.fresh else []), a.remote, "HEAD:refs/heads/" + branch)
    print("{} {}. Files: {}".format(version, "is on GitHub in the branch " + branch if a.push else "is ready but not pushed (--push)", work))


if __name__ == "__main__":
    main()
