#!/usr/bin/env python3
"""plasma_final_check.py -- run the plasma check chain in order.

Stages, in order:

  1. tools/plasma_quickcheck.py     (build PLASMASHELL + five static gates)
  2. tools/plasma_claim_check.py    (grep PLASMASHELL_*.md for stale phrases)
  3. tools/plasma_status.py         (overnight gate log summary; always
                                     exits 0, so judged conservatively from
                                     its CONSERVATIVE VERDICT line)

Each stage prints PASS or FAIL, a final RESULT line is printed, and the
process exits 1 if any stage failed.
"""

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

STAGES = [
    # (name, argv, judge) -- judge(returncode, stdout) -> bool
    ("plasma_quickcheck",
     [sys.executable, "plasma_quickcheck.py"],
     lambda rc, out: rc == 0),
    ("plasma_claim_check",
     [sys.executable, "plasma_claim_check.py"],
     lambda rc, out: rc == 0),
    # plasma_status.py always exits 0; trust only its CONSERVATIVE VERDICT
    # line, and only when it says PASS.
    ("plasma_status",
     [sys.executable, "plasma_status.py"],
     lambda rc, out: any(
         line.strip() == "CONSERVATIVE VERDICT: PASS" for line in out.splitlines()
     )),
]


def main() -> int:
    failures = 0
    for name, argv, judge in STAGES:
        proc = subprocess.run(
            argv, cwd=HERE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        ok = judge(proc.returncode, proc.stdout or "")
        if not ok:
            failures += 1
        print(f"{name}: {'PASS' if ok else 'FAIL'} (exit {proc.returncode})")
        if not ok and proc.stdout.strip():
            tail = proc.stdout.strip().splitlines()[-20:]
            for line in tail:
                print(f"    {line}")
    print(f"RESULT: {'PASS' if failures == 0 else 'FAIL'} "
          f"({len(STAGES) - failures}/{len(STAGES)} stages passed)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
