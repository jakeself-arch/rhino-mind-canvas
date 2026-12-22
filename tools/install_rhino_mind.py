#! python3
"""Install Rhino Mind Canvas, or repair it. The only step by hand; after this MCGetUpdates does the rest.

Save this one file anywhere (Downloads is fine). In Rhino 8 run _RunPythonScript and pick it. It gets the newest version
from GitHub, puts it in a folder of its own (%LOCALAPPDATA%\\RhinoMindCanvas) and points the MC... commands there. Your
project folder isn't used and isn't changed, whatever branch it is on.

CHANNEL "test" is the build with everything that waits for a test. "main" is the tested one.
"""
CHANNEL = "test"
COMMIT = ""         # leave this empty. A commit (40 characters) installs that version, to try an update from it

import re
import sys
import types
import urllib.request

import Rhino

REPO = "jakeself-arch/rhino-mind-canvas"
BRANCH = {"test": "test-version", "main": "main"}[CHANNEL]


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "rhino-mind-canvas-updater"}), timeout=20) as r:
        return r.read().decode("utf-8", "replace")


def main():
    try:
        refs = get("https://github.com/{}.git/info/refs?service=git-upload-pack".format(REPO))
        sha = COMMIT or re.search(r"([0-9a-f]{40}) refs/heads/" + re.escape(BRANCH) + r"\s", refs).group(1)
        source = get("https://raw.githubusercontent.com/{}/{}/mindcanvas/updater.py".format(REPO, sha))
    except Exception as ex:
        Rhino.RhinoApp.WriteLine("Rhino Mind Canvas: GitHub can't be reached ({}). Nothing was installed. Check the internet "
                                 "connection and run this file again.".format(ex))
        return None
    updater = types.ModuleType("rhino_mind_first_install")          # by itself, so that no version counts as loaded yet
    updater.__file__ = "updater.py"
    sys.modules[updater.__name__] = updater
    exec(compile(source, "updater.py", "exec"), updater.__dict__)
    return updater.install_first(CHANNEL, commit=COMMIT) if COMMIT else updater.install_first(CHANNEL)


if __name__ == "__main__":
    main()
