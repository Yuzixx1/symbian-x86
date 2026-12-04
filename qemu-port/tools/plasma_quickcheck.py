#!/usr/bin/env python3
"""plasma_quickcheck.py -- one-shot plasma sanity check.

Two stages, in order:

  1. genuine/desktop/build_plasmashell.py  (build PLASMASHELL.E32; run from
     genuine/desktop/ with LD_LIBRARY_PATH unset, as its docstring requires)
  2. tools/plasma_static_gates.py          (five serial static gates; run
     from the qemu-port root)

Each stage prints PASS or FAIL with its exit status (build output tail on
failure), a final RESULT line is printed, and the process exits 1 if any
stage failed.
"""
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
BUILD = PORT / "genuine" / "desktop" / "build_plasmashell.py"

STAGES = [
    ("build_plasmashell",
     [sys.executable, "build_plasmashell.py"],
     BUILD.parent,
     {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}),
    ("plasma_static_gates",
     [sys.executable, "tools/plasma_static_gates.py"],
     PORT,
     None),
]


def main() -> int:
    failures = 0
    for name, argv, cwd, env in STAGES:
        proc = subprocess.run(
            argv, cwd=cwd, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        ok = proc.returncode == 0
        if not ok:
            failures += 1
        status = "PASS" if ok else "FAIL"
        print(f"{status} {name} (exit {proc.returncode})")
        if not ok and proc.stdout.strip():
            tail = proc.stdout.strip().splitlines()[-20:]
            for line in tail:
                print(f"    {line}")
    print(f"RESULT: {'PASS' if failures == 0 else 'FAIL'} "
          f"({len(STAGES) - failures}/{len(STAGES)} stages passed)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
