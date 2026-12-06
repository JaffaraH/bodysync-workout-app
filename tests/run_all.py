"""Run everything that can be checked without a browser, and say plainly what passed.

    .venv/bin/python tests/run_all.py

1. every .py file compiles          2. pyflakes finds no real mistakes (undefined names, unused imports) if it is installed
3. every tests/test_*.py file passes (each runs in its own process, so one failure never hides another)
Exit code 0 only when all of it is clean. Run this before telling anyone a change is done.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
bad = []

# 1. compile
files = [p for p in ROOT.glob("*.py")] + [p for p in (ROOT / "tests").glob("*.py")]
for p in files:
    r = subprocess.run([PY, "-m", "py_compile", str(p)], capture_output=True, text=True)
    if r.returncode:
        bad.append(f"compile {p.name}: {r.stderr.strip()[-200:]}")
print(f"compiled {len(files)} files")

# 2. pyflakes (only what is a real mistake: undefined names; unused imports are listed but do not fail)
r = subprocess.run([PY, "-m", "pyflakes", *[str(p) for p in files]], capture_output=True, text=True)
if "No module named pyflakes" in r.stderr:
    print("pyflakes not installed: skipped (pip install pyflakes)")
else:
    hard = [l for l in r.stdout.splitlines() if "undefined name '" in l or "syntax" in l.lower()]
    soft = [l for l in r.stdout.splitlines() if l not in hard]
    print(f"pyflakes: {len(hard)} real problems, {len(soft)} style notes")
    bad += [f"pyflakes {l}" for l in hard]

# 3. the tests
for t in sorted((ROOT / "tests").glob("test_*.py")):
    r = subprocess.run([PY, str(t)], capture_output=True, text=True, cwd=ROOT)
    ok = r.returncode == 0 and "all passed" in r.stdout
    print(f"{'ok  ' if ok else 'FAIL'} {t.name}")
    if not ok:
        bad.append(f"{t.name}: {(r.stderr or r.stdout).strip()[-300:]}")

print("\nALL CLEAN" if not bad else "\nPROBLEMS:\n" + "\n".join(bad))
sys.exit(1 if bad else 0)
