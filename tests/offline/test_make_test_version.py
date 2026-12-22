"""tools/make_test_version.py on a scratch repository: merging, numbering, a conflict that is fixed by hand, a part added
later, a failing test, and a project folder with unsaved work that stays as it is. Needs git."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TMP = tempfile.mkdtemp(prefix="test version ")
ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.path.join(TMP, "gitconfig"), GIT_CONFIG_NOSYSTEM="1", TMPDIR=TMP, TEMP=TMP, TMP=TMP)
HUB, ME = os.path.join(TMP, "hub.git"), os.path.join(TMP, "me")


def git(*args, **kw):
    p = subprocess.run(["git"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV, cwd=kw.get("cwd", ME))
    assert p.returncode == 0, p.stdout.decode()
    return p.stdout.decode().strip()


def put(name, s, top=ME):
    p = os.path.join(top, *name.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(s)


def branch(name, files, base="main"):
    git("switch", "-q", "-c", name, "origin/" + base)
    for n, s in files.items():
        put(n, s)
    git("add", "-A")
    git("commit", "-q", "-m", name)
    git("push", "-q", "origin", name)


def tool(*args):
    p = subprocess.run([sys.executable, os.path.join(ME, "tools", "make_test_version.py")] + list(args), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, env=ENV, cwd=TMP)
    return p.returncode, p.stdout.decode("utf-8", "replace")


def show(name, ref="test-version"):
    return git("--git-dir", HUB, "show", ref + ":" + name, cwd=TMP)


subprocess.check_call(["git", "config", "--file", ENV["GIT_CONFIG_GLOBAL"], "user.name", "t"])
subprocess.check_call(["git", "config", "--file", ENV["GIT_CONFIG_GLOBAL"], "user.email", "t@t"])
subprocess.check_call(["git", "init", "-q", "--bare", HUB])
os.makedirs(ME)
git("init", "-q", "-b", "main")
git("remote", "add", "origin", HUB)
for n in ("mindcanvas/updater.py", "tools/make_test_version.py", ".gitattributes"):
    put(n, open(os.path.join(ROOT, *n.split("/")), encoding="utf-8").read())
for n in ("mindcanvas/boot.py", "mindcanvas/engine.py", "commands/MCSetup.py", "commands/MCGetUpdates.py", "tools/install.py",
          "tools/mindcanvas_launcher.py"):
    put(n, "x = 1\n")
put("library/materials/core.json", "{}")
put("version.json", '{"version": "0.2.0"}\n')
put("WHATS_NEW.txt", "Updates\n- One click\n")
put("tests/in_rhino.txt", "tests/test_ui.py\n")
put("tests/offline/run_all.py", "import os, sys\nsys.exit(os.path.exists(os.path.join(os.path.dirname(__file__), 'fails')))\n")
put("shared.txt", "one\n")
put("tools/test_version.json", json.dumps({"base": "main", "branch": "test-version", "parts": [
    {"title": "Cabinets", "branch": "cab", "pull": 16, "test": "tests/test_cab.py", "news": ["Boxes"]},
    {"title": "Trim", "branch": "trim"}]}))
git("add", "-A")
git("commit", "-q", "-m", "first")
git("push", "-q", "origin", "main")
branch("cab", {"cab.txt": "c\n", "shared.txt": "one\ncab\n"})
branch("trim", {"trim.txt": "t\n"})
git("switch", "-q", "-c", "unsaved", "main")
put("shared.txt", "unsaved work\n")                  # the project folder is busy with something else
put("new.txt", "mine\n")
state = git("status", "--porcelain")

code, out = tool()
assert code == 0 and "0.2.0-test.1 is ready but not pushed" in out and "test-version" not in git("--git-dir", HUB, "branch", cwd=TMP), out
code, out = tool("--push")
assert code == 0 and "0.2.0-test.1 is on GitHub" in out, out
v = json.loads(show("version.json"))
assert v["version"] == "0.2.0-test.1" and [p["title"] for p in v["parts"]] == ["Cabinets", "Trim"]
assert show("WHATS_NEW.txt") == "Cabinets\n- Boxes\n\nUpdates\n- One click" and show("cab.txt") == "c" and show("trim.txt") == "t"
assert show("tests/in_rhino.txt") == "tests/test_ui.py\ntests/test_cab.py"
assert "already has everything" in tool("--push")[1]

# a part added later, on the same line as another one
git("stash", "-q", "-u")
branch("porch", {"porch.txt": "p\n", "shared.txt": "one\nporch\n", "WHATS_NEW.txt": "Porches\n- Steps\n\nUpdates\n- One click\n"})
git("switch", "-q", "unsaved")
git("stash", "pop", "-q")
assert git("status", "--porcelain") == state
code, out = tool("--push", "--add", "porch", "Porches", "--news", "Steps")
assert code and "shared.txt" in out and "--work" in out, out
assert json.loads(show("version.json"))["version"] == "0.2.0-test.1"
work = out.split('--work "')[1].split('"')[0]
assert "not committed yet" in tool("--work", work)[1]
put("shared.txt", "one\ncab\nporch\n", work)
git("add", "-A", cwd=work)
git("commit", "-q", "--no-edit", cwd=work)
code, out = tool("--push", "--work", work, "--add", "porch", "Porches", "--news", "Steps", "--test", "tests/test_porch.py", "--before", "cab")
assert code == 0 and "0.2.0-test.2" in out, out
assert show("shared.txt") == "one\ncab\nporch" and show("WHATS_NEW.txt").count("- Steps") == 1 and show("WHATS_NEW.txt").count("- Boxes") == 1
assert [p["branch"] for p in json.loads(show("tools/test_version.json"))["parts"]] == ["porch", "cab", "trim"]
assert show("tests/in_rhino.txt").split("\n") == ["tests/test_ui.py", "tests/test_porch.py", "tests/test_cab.py"]

# a branch moves on: the fix from before holds, and the main version gets a new number
git("stash", "-q", "-u")
git("switch", "-q", "cab")
put("cab.txt", "better\n")
git("commit", "-q", "-a", "-m", "better")
git("push", "-q", "origin", "cab")
code, out = tool("--skip", "cab")
assert code == 0 and "Cabinets stays as it is" in out and "already has everything" in out, out
code, out = tool("--push")
assert code == 0 and "0.2.0-test.3" in out and show("cab.txt") == "better", out
git("switch", "-q", "main")
put("version.json", '{"version": "0.3.0"}\n')
git("commit", "-q", "-a", "-m", "0.3.0")
git("push", "-q", "origin", "main")
code, out = tool("--push")
assert code == 0 and "0.3.0-test.1" in out and json.loads(show("version.json"))["version"] == "0.3.0-test.1", out

# other words about a part take the place of the old ones
code, out = tool("--push", "--add", "cab", "Cabinets", "--news", "Better boxes", "--news", "Doors")
assert code == 0 and "Cabinets\n- Better boxes\n- Doors\n\n" in show("WHATS_NEW.txt") and "- Boxes" not in show("WHATS_NEW.txt"), show("WHATS_NEW.txt")
assert "- One click" in show("WHATS_NEW.txt") and "- Steps" in show("WHATS_NEW.txt")

# a branch that goes on: only what is ready comes along, also in the next versions, until it is added again
branch("deck", {"deck.txt": "ready\n"})
ready = git("rev-parse", "HEAD")
put("deck.txt", "half done\n")
git("commit", "-q", "-a", "-m", "half done")
git("push", "-q", "origin", "deck")
code, out = tool("--add", "deck", "Decks", "--at", git("rev-parse", "origin/cab"))
assert code and "is not a commit of deck" in out, out
code, out = tool("--push", "--add", "deck", "Decks", "--at", ready[:8])
assert code == 0 and show("deck.txt") == "ready", out
assert [p["commit"] for p in json.loads(show("version.json"))["parts"] if p["branch"] == "deck"] == [ready[:10]]
code, out = tool("--push")
assert code == 0 and "already has everything" in out and show("deck.txt") == "ready", out
code, out = tool("--push", "--add", "deck", "Decks")
assert code == 0 and show("deck.txt") == "half done", out

# a failing test keeps it here; a branch that is gone doesn't stop it
git("switch", "-q", "trim")
put("tests/offline/fails", "")
git("add", "-A")
git("commit", "-q", "-m", "breaks")
git("push", "-q", "origin", "trim")
code, out = tool("--push")
assert code and "Not pushed" in out and json.loads(show("version.json"))["version"] == "0.3.0-test.4", out
git("push", "-q", "origin", "--delete", "trim")
git("fetch", "-q", "--prune", "origin")
assert "is gone" in tool()[1]
git("switch", "-q", "unsaved")
git("stash", "pop", "-q")
assert git("status", "--porcelain") == state
shutil.rmtree(TMP, ignore_errors=True)
print("test_make_test_version: OK")
