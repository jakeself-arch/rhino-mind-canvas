"""Run every offline test, a few at a time (plain Python 3, no Rhino): python tests/offline/run_all.py
No more at once than the computer has cores: some tests time what they do, and a crowd makes them slow."""
import glob
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))


def run(f):
    return f, subprocess.run([sys.executable, f], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


bad = 0
with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as pool:
    for f, p in pool.map(run, sorted(glob.glob(os.path.join(HERE, "test_*.py")))):
        print("{}  {}".format("ok  " if p.returncode == 0 else "FAIL", os.path.basename(f)))
        if p.returncode:
            bad += 1
            print(p.stdout.decode("utf-8", "replace"))
sys.exit(1 if bad else 0)
