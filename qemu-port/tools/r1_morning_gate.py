#!/usr/bin/env python3
"""r1_morning_gate.py -- the single command to run once the #UD/ordinal-0
loader fixes land.

Five serial, clean-environment stages:

  1. make build/kernfull.elf                       (rebuild the port kernel)
  2. tools/r1_genuine_gui_boot_test.py             (genuine GUI boot chain)
  3. tools/r1_genuine_first_pixel_test.py          (first visible window)
  4. tools/r1_s60_phone_ui_test.py                 (S60 phone UI screenshot)
  5. tools/r1_final_verify.py                      (authoritative 15-row roster)

Serialisation rule: every QEMU harness takes
flock(qemu-port/.sybian/qemu-slot.lock) ITSELF, so this runner must NOT wrap
them in an outer flock (that self-deadlocks). Stages run strictly one after
another, never in parallel.

Environment: LD_LIBRARY_PATH and R1_FS_CHANNEL are removed from every stage's
environment.

Each stage's output is captured to /tmp/opencode/morning_<stage>.log. A
compact stage/exit/RESULT table is printed, and the process exits nonzero if
any stage fails.

--dry-run prints the planned commands and validates each tool file exists;
nothing is executed, no lock is taken and no QEMU is launched.

Validate this file with `python3 -m py_compile tools/r1_morning_gate.py` and
`python3 tools/r1_morning_gate.py --dry-run` only; do not run the stages.
"""
import argparse
import os
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
OUTDIR = Path("/tmp/opencode")

CLEANED_VARS = ("LD_LIBRARY_PATH", "R1_FS_CHANNEL")

# (short name, argv run from PORT, tool file whose existence --dry-run
#  validates, log file name, human description)
STAGES = [
    ("kernfull", ["make", "build/kernfull.elf"], PORT / "Makefile",
     "morning_kernfull.log", "rebuild the port kernel"),
    ("gui_boot", [sys.executable, "tools/r1_genuine_gui_boot_test.py"],
     PORT / "tools" / "r1_genuine_gui_boot_test.py",
     "morning_gui_boot.log", "genuine GUI boot chain (EFILE -> ESHELL)"),
    ("first_pixel", [sys.executable, "tools/r1_genuine_first_pixel_test.py"],
     PORT / "tools" / "r1_genuine_first_pixel_test.py",
     "morning_first_pixel.log", "first visible-window pixel proof"),
    ("s60_phone_ui", [sys.executable, "tools/r1_s60_phone_ui_test.py"],
     PORT / "tools" / "r1_s60_phone_ui_test.py",
     "morning_s60_phone_ui.log", "S60 phone UI screenshot proof"),
    ("final_verify", [sys.executable, "tools/r1_final_verify.py"],
     PORT / "tools" / "r1_final_verify.py",
     "morning_final_verify.log", "authoritative 15-row verification roster"),
]


def clean_env():
    """Remove the two guest-visible build switches from the environment."""
    env = dict(os.environ)
    for k in CLEANED_VARS:
        env.pop(k, None)
    return env


def dry_run():
    missing = [tool for _, _, tool, _, _ in STAGES if not tool.exists()]
    print("r1_morning_gate --dry-run: planned stages (nothing executed):")
    print(f"cwd: {PORT}")
    print(f"env: {', '.join(CLEANED_VARS)} removed from every stage")
    print()
    for i, (name, argv, tool, logname, desc) in enumerate(STAGES, 1):
        mark = "" if tool.exists() else f"  [MISSING: {tool}]"
        print(f"{i:2d}. {name:<14s} {desc}")
        print(f"     {' '.join(shlex.quote(str(a)) for a in argv)}")
        print(f"     log -> {OUTDIR / logname}")
        print(f"     tool: {tool}{mark}")
    print()
    if missing:
        names = ", ".join(str(m) for m in missing)
        print(f"DRY-RUN FAIL: missing tool file(s): {names}")
        return 1
    print("DRY-RUN OK: all tool files present; no stages executed, no QEMU launched.")
    return 0


def run_stage(name, argv, logname, env):
    logpath = OUTDIR / logname
    logpath.parent.mkdir(parents=True, exist_ok=True)
    cmd = " ".join(shlex.quote(str(a)) for a in argv)
    print(f"== {name}: {cmd}", flush=True)
    print(f"     log -> {logpath}", flush=True)
    with open(logpath, "w", errors="replace") as logf:
        proc = subprocess.run(argv, cwd=PORT, stdout=logf,
                              stderr=subprocess.STDOUT, env=env)
    return proc.returncode, logpath


def main():
    ap = argparse.ArgumentParser(
        description=__doc__.splitlines()[0],
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true",
                    help="print the planned commands and validate each tool "
                    "file exists; run nothing, take no lock, launch no QEMU")
    args = ap.parse_args()

    env = clean_env()
    if args.dry_run:
        return dry_run()

    results = []
    for name, argv, _tool, logname, _desc in STAGES:
        rc, logpath = run_stage(name, argv, logname, env)
        results.append((name, rc, logpath))

    print()
    print("r1_morning_gate: stage results")
    print(f"{'STAGE':<14s} {'EXIT':>4s}  RESULT  LOG")
    print(f"{'-' * 14} {'-' * 4}  {'-' * 6}  {'-' * 8}")
    failed = []
    for name, rc, logpath in results:
        result = "PASS" if rc == 0 else "FAIL"
        if rc != 0:
            failed.append(name)
        print(f"{name:<14s} {rc:>4d}   {result:<6s} {logpath}")
    print()
    if failed:
        print(f"MORNING GATE: FAIL ({len(failed)} stage(s) failed: "
              f"{', '.join(failed)})")
        return 1
    print("MORNING GATE: PASS (all stages passed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
