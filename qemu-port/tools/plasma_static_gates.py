#!/usr/bin/env python3
"""plasma_static_gates.py -- the static gate runner for the plasma marker work.

Five serial stages, run from the qemu-port root, in order:

  1. tools/r1_s60_volume_manifest_test.py         (S60 volume manifest roster)
  2. python3 -m py_compile tools/*.py             (syntax check every tool)
  3. tools/patch_rom_drive.py --verify            (ROM drive patch verify)
  4. tools/plasma_marker_lint.py                  (plasma marker lint)
  5. tools/r1_plasma_provenance_test.py           (plasma provenance)

Each stage prints PASS or FAIL with its exit status, a final RESULT line is
printed, and the process exits 1 if any stage failed.
"""
import glob
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent

STAGES = [
    ("volume_manifest", [sys.executable, "tools/r1_s60_volume_manifest_test.py"]),
    ("py_compile", [sys.executable, "-m", "py_compile"] + sorted(glob.glob(str(PORT / "tools" / "*.py")))),
    ("patch_rom_drive", [sys.executable, "tools/patch_rom_drive.py", "--verify"]),
    ("marker_lint", [sys.executable, "tools/plasma_marker_lint.py"]),
    ("plasma_provenance", [sys.executable, "tools/r1_plasma_provenance_test.py"]),
]


def main() -> int:
    failures = 0
    for name, argv in STAGES:
        proc = subprocess.run(
            argv, cwd=PORT,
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
