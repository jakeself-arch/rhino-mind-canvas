"""Run every offline test at once (plain Python 3, no Rhino): python tests/offline/run_all.py"""
import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
jobs = [(f, subprocess.Popen([sys.executable, f], stdout=subprocess.PIPE, stderr=subprocess.STDOUT))
        for f in sorted(glob.glob(os.path.join(HERE, "test_*.py")))]
bad = 0
for f, p in jobs:
    out = p.communicate()[0].decode("utf-8", "replace")
    print("{}  {}".format("ok  " if p.returncode == 0 else "FAIL", os.path.basename(f)))
    if p.returncode:
        bad += 1
        print(out)
sys.exit(1 if bad else 0)
