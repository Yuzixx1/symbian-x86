#!/usr/bin/env python3
"""r1_plasma_screens_probe.py -- plasma desktop three-screen probe.

Reuses r1_plasma_desktop_test as a library (staging, clean env, qemu_argv,
wait_for, qmp_screendump) and drives one QEMU boot through three screens:

  1. boot, type PLASMASHELL.E32, wait for 'PLASMA: S60 menu grid drawn',
     dump /tmp/opencode/plasma_screen_main.png
  2. inject Enter (b"\\r"), wait for 'PLASMA: submenu opened',
     dump /tmp/opencode/plasma_screen_sub.png
  3. inject Esc (b"\\x1b"), wait for 'PLASMA: submenu closed',
     dump /tmp/opencode/plasma_screen_back.png

then terminates QEMU.  Exit 0 only if all three markers were seen and all
three PNGs exist with more than 20 distinct colours; a compact PASS/FAIL
summary is printed either way.  Takes the qemu-slot flock itself
(qemu-port/.sybian/qemu-slot.lock) so QEMU stays serialized.

--dry-run prints the plan without booting anything.

Usage (from qemu-port/):
  python3 tools/r1_plasma_screens_probe.py --dry-run
  python3 tools/r1_plasma_screens_probe.py
"""
import argparse
import fcntl
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r1_plasma_desktop_test as h  # noqa: E402

OUTDIR = Path("/tmp/opencode")
MAIN_PNG = OUTDIR / "plasma_screen_main.png"
SUB_PNG = OUTDIR / "plasma_screen_sub.png"
BACK_PNG = OUTDIR / "plasma_screen_back.png"
LOG = OUTDIR / "plasma_screen_probe.log"

GRID_MARKER = b"PLASMA: S60 menu grid drawn"
OPEN_MARKER = b"PLASMA: submenu opened"
CLOSE_MARKER = b"PLASMA: submenu closed"
ENTER_KEY = b"\r"
ESC_KEY = b"\x1b"
MIN_DISTINCT = 20
SETTLE = 2.0        # settle after a draw marker before the screendump


def distinct(png):
    count, w, hh = h.distinct_colours(png)
    return count, (w, hh)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan; boot nothing")
    args = ap.parse_args()

    print("== r1_plasma_screens_probe")
    print(f"ISO      : {h.ISO}")
    print(f"shell    : {h.PLASMASHELL}")
    print(f"assets   : {h.ASSETS_RAW}")

    if args.dry_run:
        print("\n-- plan (dry run, nothing booted)")
        print(f"   1. flock {h.LOCK}")
        print(f"   2. stage {len(h.staged_set())} files onto "
              f"{h.DISK.name} (harness staging reused)")
        print(f"   3. boot qemu-system-i386 -M q35 -m 128 -vga std "
              f"(QMP {h.SOCK.name}), serial -> {LOG}")
        print(f"   4. wait for {h.PROMPT.decode().strip()!r} "
              f"(<={h.PROMPT_WAIT}s), type 'PLASMASHELL.E32'")
        print(f"   5. wait for {GRID_MARKER.decode()!r} (<= {h.PLASMA_WAIT}s), "
              f"settle {SETTLE}s, QMP screendump -> {MAIN_PNG}")
        print(f"   6. inject Enter, wait for {OPEN_MARKER.decode()!r} "
              f"(<= {h.SUBMENU_WAIT}s), screendump -> {SUB_PNG}")
        print(f"   7. inject Esc, wait for {CLOSE_MARKER.decode()!r} "
              f"(<= {h.SUBMENU_WAIT}s), screendump -> {BACK_PNG}")
        print("   8. terminate QEMU; pass iff all three markers seen and all "
              f"three PNGs have > {MIN_DISTINCT} distinct colours")
        print("\nRESULT: DRY-RUN (no QEMU launched)")
        return 0

    missing = [p for p in (h.PLASMASHELL, h.ASSETS_RAW) if not p.exists()]
    if missing:
        print(f"\nRESULT: FAIL (missing input(s): "
              + ", ".join(str(m) for m in missing) + ")")
        return 1
    for tool in ("qemu-system-i386", "mkfs.fat", "mmd", "mcopy"):
        if not shutil.which(tool):
            print(f"\nRESULT: FAIL (required tool missing: {tool})")
            return 1
    try:
        import PIL  # noqa: F401
    except Exception as exc:
        print(f"\nRESULT: FAIL (Pillow required for the colour count: {exc})")
        return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)

    h.LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(h.LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)   # serialise every QEMU run
        try:
            print("\n== staging the volume (harness staging reused)")
            if not h.stage_disk(h.staged_set()):
                print("\nRESULT: FAIL (staging)")
                return 1

            markers = {GRID_MARKER: False, OPEN_MARKER: False,
                       CLOSE_MARKER: False}
            shots = {MAIN_PNG: False, SUB_PNG: False, BACK_PNG: False}
            print(f"\n== booting {h.ISO} (serial -> {LOG})")
            for p in (LOG, h.SOCK, MAIN_PNG, SUB_PNG, BACK_PNG):
                if p.exists():
                    p.unlink()
            with open(LOG, "wb") as lf:
                vm = subprocess.Popen(h.qemu_argv(), stdin=subprocess.PIPE,
                                      stdout=lf, stderr=subprocess.STDOUT,
                                      env=h.clean_env())
                try:
                    pos = h.wait_for(LOG, h.PROMPT, 0, h.PROMPT_WAIT)
                    print(f"  [INFO] prompt seen; typing {h.FAT_NAME!r}",
                          flush=True)
                    vm.stdin.write(h.FAT_NAME.encode() + b"\n")
                    vm.stdin.flush()
                    pos = h.wait_for(LOG, GRID_MARKER, pos, h.PLASMA_WAIT)
                    markers[GRID_MARKER] = True
                    print(f"  [INFO] {GRID_MARKER.decode()!r} seen; settling "
                          f"{SETTLE}s before the main screendump", flush=True)
                    time.sleep(SETTLE)
                    shots[MAIN_PNG] = h.qmp_screendump(h.SOCK, MAIN_PNG)

                    print("  [INFO] injecting Enter (0x0d) to open the "
                          "submenu", flush=True)
                    vm.stdin.write(ENTER_KEY)
                    vm.stdin.flush()
                    pos = h.wait_for(LOG, OPEN_MARKER, pos, h.SUBMENU_WAIT)
                    markers[OPEN_MARKER] = True
                    print(f"  [INFO] {OPEN_MARKER.decode()!r} seen; settling "
                          f"{SETTLE}s before the submenu screendump",
                          flush=True)
                    time.sleep(SETTLE)
                    shots[SUB_PNG] = h.qmp_screendump(h.SOCK, SUB_PNG)

                    print("  [INFO] injecting Esc (0x1b) to close it",
                          flush=True)
                    vm.stdin.write(ESC_KEY)
                    vm.stdin.flush()
                    h.wait_for(LOG, CLOSE_MARKER, pos, h.SUBMENU_WAIT)
                    markers[CLOSE_MARKER] = True
                    print(f"  [INFO] {CLOSE_MARKER.decode()!r} seen; settling "
                          f"{SETTLE}s before the back screendump", flush=True)
                    time.sleep(SETTLE)
                    shots[BACK_PNG] = h.qmp_screendump(h.SOCK, BACK_PNG)
                except (RuntimeError, OSError) as exc:
                    print(f"  [WARN] {exc}", flush=True)
                finally:
                    vm.terminate()
                    try:
                        vm.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        vm.kill()
                        vm.wait()
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    print("\n== gates")
    ok = True
    for m in (GRID_MARKER, OPEN_MARKER, CLOSE_MARKER):
        good = markers[m]
        ok &= good
        print(f"  [{'PASS' if good else 'FAIL'}] marker {m.decode()!r}")
    for png in (MAIN_PNG, SUB_PNG, BACK_PNG):
        exists = png.exists()
        count, size = distinct(png) if exists else (None, None)
        good = exists and count is not None and count > MIN_DISTINCT
        ok &= good
        detail = (f"{count} distinct colours in {size[0]}x{size[1]}"
                  if count is not None else
                  "unreadable" if exists else "missing")
        print(f"  [{'PASS' if good else 'FAIL'}] {png} > "
              f"{MIN_DISTINCT} distinct colours: {detail}")

    text = LOG.read_text(errors="replace") if LOG.exists() else ""
    faults = [ln.strip() for ln in text.splitlines()
              if any(k in ln for k in h.FAULT_KEYS)]
    if faults:
        print(f"  [INFO] fault lines in the serial log: {faults[:3]}")
    no_faults = not faults
    ok &= no_faults
    print(f"  [{'PASS' if no_faults else 'FAIL'}] no FAULT/PANIC lines in "
          f"{LOG.name}: {len(faults)} fault line(s)")

    print(f"\nserial log: {LOG}")
    print("\nRESULT: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
