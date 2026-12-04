#!/usr/bin/env python3
"""r1_plasma_nav_stress.py -- plasma desktop navigation stress harness.

Reuses tools/r1_plasma_desktop_test.py as a library (lock path, log paths,
qemu argv, wait_for): boot the plasma desktop, type PLASMASHELL.E32 at the
prompt, wait for 'PLASMA: screen main', inject a deterministic key sequence
(20 arrows, 5 Enter/Backspace pairs, 3 F1/F2 pairs, short waits between
keys), dump one final screendump to /tmp/opencode/plasma_nav_end.png and
assert no FAULT/PANIC lines and at least 10 PLASMA: screen/submenu markers.

--dry-run prints the plan and injects nothing.
"""
import argparse
import fcntl
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import r1_plasma_desktop_test as desktop  # noqa: E402

OUTDIR = Path("/tmp/opencode")
END_PNG = OUTDIR / "plasma_nav_end.png"

ARROWS = (b"\x1b[C", b"\x1b[B", b"\x1b[D", b"\x1b[A")  # right/down/left/up
ENTER = b"\r"
BACKSPACE = b"\x08"
F1 = b"\x1bOP"
F2 = b"\x1bOQ"
KEY_WAIT = 0.2
MARKER_MIN = 10
PROMPT_WAIT = 240.0  # boot is slow; desktop test's 150s timed out once


def inject_sequence(stdin_write):
    """20 arrows, then 5 Enter/Backspace pairs, then 3 F1/F2 pairs."""
    n = 0
    for i in range(20):
        stdin_write(ARROWS[i % len(ARROWS)])
        n += 1
    for _ in range(5):
        stdin_write(ENTER)
        time.sleep(KEY_WAIT)
        stdin_write(BACKSPACE)
        n += 1
    for _ in range(3):
        stdin_write(F1)
        time.sleep(KEY_WAIT)
        stdin_write(F2)
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan and boot nothing")
    args = ap.parse_args()

    if args.dry_run:
        print("plan: boot plasma desktop, type PLASMASHELL.E32,")
        print("  wait for 'PLASMA: screen main',")
        print("  inject 20 arrows + 5 Enter/Backspace + 3 F1/F2 pairs,")
        print(f"  screendump {END_PNG}, assert >= {MARKER_MIN} markers,")
        print("  no FAULT/PANIC lines")
        return 0

    # Never let a stale PNG from a previous run masquerade as fresh evidence.
    if END_PNG.exists():
        END_PNG.unlink()

    # Hold the qemu-slot lock for the whole boot + injection window.
    desktop.LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(desktop.LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        argv = desktop.qemu_argv()
        print("== booting", " ".join(str(a) for a in argv[:2]), "...")
        with open(desktop.LOG, "wb") as lf:
            vm = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=lf,
                                  stderr=subprocess.STDOUT,
                                  env=desktop.clean_env())
            shot_ok = False
            try:
                pos = desktop.wait_for(desktop.LOG, desktop.PROMPT, 0,
                                       PROMPT_WAIT)
                print("  [INFO] prompt seen at byte", pos)
                vm.stdin.write(desktop.TYPE_COMMAND.encode() + b"\n")
                vm.stdin.flush()
                pos = desktop.wait_for(desktop.LOG, b"PLASMA: screen main",
                                       pos, desktop.PLASMA_WAIT)
                print("  [INFO] PLASMA: screen main seen at byte", pos)
                injected = inject_sequence(lambda b: (vm.stdin.write(b),
                                                      vm.stdin.flush()))
                print("  [INFO] injected", injected, "keys")
                # Dump the final frame while the VM and its QMP socket are
                # still alive.  qmp_screendump() cannot work after terminate().
                time.sleep(1)
                shot_ok = desktop.qmp_screendump(desktop.SOCK, END_PNG)
                print("  [INFO] final screendump:",
                      "OK" if shot_ok else "FAILED")
            finally:
                vm.terminate()
                try:
                    vm.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    vm.kill()
                    vm.wait()

        text = desktop.LOG.read_text(errors="replace") if desktop.LOG.exists() else ""
        faults = [ln for ln in text.splitlines()
                  if "FAULT" in ln or "PANIC" in ln]
        markers = text.count("PLASMA: screen") + text.count("submenu")
        print("== markers:", markers, "(min", MARKER_MIN, ")")
        print("== faults:", len(faults))
        for ln in faults[:10]:
            print("       ", ln)
        ok = markers >= MARKER_MIN and not faults and shot_ok
        print("\nRESULT:", "PASS" if ok else "FAIL")
        print("  final screendump:", "OK" if shot_ok else "FAILED")
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
