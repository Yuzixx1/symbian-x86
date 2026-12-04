#!/usr/bin/env python3
"""r1_plasma_idle_probe.py -- PLASMASHELL idle enter/leave probe (F1/F2).

Reuses r1_plasma_desktop_test as a library: stages the same boot set onto the
same FAT32 geometry, boots the same GRUB ISO headless with a QMP socket, types
PLASMASHELL.E32 (bare FAT name, no manifest entry) at the C:/> prompt, waits
for `PLASMA: screen main`, then probes the idle screen state machine:

  1. inject F1 (\\x1bOP)  -> wait for `PLASMA: screen idle`
  2. QMP screendump      -> /tmp/opencode/plasma_idle.png
  3. inject Down (\\x1b[B) x2 -> wait for `PLASMA: idle focus Search`
  4. inject Enter (\\r)   -> wait for `PLASMA: search opened`
  5. type "s60"          -> wait for `PLASMA: search text 3`
  6. QMP screendump      -> /tmp/opencode/plasma_search.png (panel still
     open, showing DrawSearchPanel with the typed text)
  7. inject Esc (Esc Esc) -> wait for `PLASMA: search closed`
  8. inject Down (\\x1b[B) -> wait for `PLASMA: idle focus Telephone`
  9. inject Enter (\\r)   -> wait for `PLASMA: dock pressed Telephone`
 10. inject Esc (Esc Esc) -> wait for `PLASMA: submenu closed` (Telephone
     stub closed, back on idle)
 11. inject F2 (\\x1bOQ)  -> wait for `PLASMA: screen main` again
 12. QMP screendump      -> /tmp/opencode/plasma_idle_back.png

The whole boot runs under the shared qemu-slot flock
(r1_plasma_desktop_test.LOCK) so it never races another QEMU harness.  The
library's DISK/FSIMG/SOCK globals are pointed at this probe's own files so a
concurrent desktop run can never collide with them.

--dry-run prints the staged set, the typed command, the marker/key timeline
and the screendump paths, then exits 0 without booting anything.

Exit codes (real run): 0 only if all eight markers are seen (main -> idle ->
focus Search -> search opened -> search text -> search closed -> dock pressed
Telephone -> main) and
all three PNGs are valid (PNG signature, > 1000 bytes, Pillow-openable);
1 on any miss or missing tool; 0 on SKIP when the producing
step (genuine/desktop build / make_symbian_assets) has not run yet, mirroring
r1_plasma_desktop_test.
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
import r1_plasma_desktop_test as desktop  # noqa: E402

OUTDIR = desktop.OUTDIR
PNG_IDLE = OUTDIR / "plasma_idle.png"
PNG_BACK = OUTDIR / "plasma_idle_back.png"
PNG_SEARCH = OUTDIR / "plasma_search.png"
SOCK = OUTDIR / "plasma_idle.qmp.sock"
DISK = OUTDIR / "plasma_idle.img"
FSIMG = OUTDIR / "plasma_idle_fs.img"
LOG = OUTDIR / "plasma_idle.log"

TYPE_COMMAND = "PLASMASHELL.E32"        # bare FAT name at the C:/> prompt
MAIN_MARKER = b"PLASMA: screen main"
IDLE_MARKER = b"PLASMA: screen idle"
F1_KEY = b"\x1bOP"                      # enter idle
F2_KEY = b"\x1bOQ"                      # leave idle -> main
DOWN_KEY = b"\x1b[B"                    # idle: next widget (clock -> Search)
ENTER_KEY = b"\r"                       # idle: open the focused Search panel
ESC_KEY = b"\x1b\x1b"                   # close Search (a lone Esc byte is
                                        # swallowed by the decoder until the
                                        # next key arrives, so send Esc Esc)
SEARCH_TEXT = "s60"                     # typed into the Search entry line

FOCUS_SEARCH_MARKER = b"PLASMA: idle focus Search"
SEARCH_OPEN_MARKER = b"PLASMA: search opened"
SEARCH_CLOSED_MARKER = b"PLASMA: search closed"
FOCUS_TELEPHONE_MARKER = b"PLASMA: idle focus Telephone"
DOCK_PRESSED_MARKER = b"PLASMA: dock pressed Telephone"
SUBMENU_CLOSED_MARKER = b"PLASMA: submenu closed"
SEARCH_TEXT_MARKER = (b"PLASMA: search text "
                      + str(len(SEARCH_TEXT)).encode())

PROMPT_WAIT = desktop.PROMPT_WAIT       # boot chain -> C:/> (VBE boot is slow)
MAIN_WAIT = desktop.PLASMA_WAIT         # typed command -> screen main
KEY_WAIT = 30.0                         # injected F1/F2 -> transition marker

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PNG_MIN_BYTES = 1000
FAULT_KEYS = desktop.FAULT_KEYS

rows = []


def row(name, ok, detail=""):
    rows.append((bool(ok), name, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f": {detail}" if detail else ""), flush=True)
    return ok


def png_valid(png):
    """(ok, detail): PNG signature, > PNG_MIN_BYTES, Pillow-openable."""
    if not png.exists():
        return False, "missing"
    size = png.stat().st_size
    if size <= PNG_MIN_BYTES:
        return False, f"only {size} bytes (<= {PNG_MIN_BYTES})"
    if png.read_bytes()[:8] != PNG_MAGIC:
        return False, "not a PNG (bad signature)"
    try:
        from PIL import Image
        with Image.open(png) as im:
            im.load()
            w, h = im.size
            colours = len(im.convert("RGB").getcolors(maxcolors=1 << 24) or [])
    except Exception as exc:
        return False, f"Pillow cannot open it: {exc}"
    return True, f"{size} bytes, {w}x{h}, {colours} distinct colours"


def wait_marker(needle, pos, timeout, vm):
    """Scan LOG from byte offset `pos` for `needle`; fail fast if qemu dies."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if vm.poll() is not None:
            raise RuntimeError(
                f"qemu exited rc={vm.returncode} before {needle!r}")
        try:
            data = LOG.read_bytes()[pos:]
        except OSError:
            data = b""
        i = data.find(needle)
        if i >= 0:
            return pos + i + len(needle)
        time.sleep(0.15)
    raise RuntimeError(
        f"serial log missing {needle!r} within {timeout}s (see {LOG})")


def inject(vm, key, why):
    print(f"  [INFO] injecting {why} (0x{key.hex()})", flush=True)
    vm.stdin.write(key)
    vm.stdin.flush()


def boot_probe():
    """Real run.  Returns True only if all markers hit and both PNGs valid."""
    # Point the library's staging/boot globals at this probe's files (the
    # library itself does the same trick for its --tag runs).
    desktop.DISK, desktop.FSIMG, desktop.SOCK = DISK, FSIMG, SOCK
    staged = desktop.staged_set()
    for p in (LOG, SOCK, PNG_IDLE, PNG_BACK, PNG_SEARCH):
        if p.exists():
            p.unlink()

    print("== staging the FAT disk (r1_plasma_desktop_test.stage_disk)")
    if not desktop.stage_disk(staged):
        row("staged disk built", False, "stage_disk failed")
        return False

    hits = {"main": False, "idle": False, "search focus": False,
            "search opened": False, "search text": False,
            "search closed": False, "dock pressed": False,
            "main again": False}
    shot_idle = shot_back = shot_search = False
    argv = desktop.qemu_argv()
    print(f"== booting {desktop.ISO} with -vga std + QMP {SOCK.name}",
          flush=True)
    desktop.LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(desktop.LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)   # hold the qemu slot
        try:
            with open(LOG, "wb") as lf:
                vm = subprocess.Popen(argv, stdin=subprocess.PIPE,
                                      stdout=lf, stderr=subprocess.STDOUT,
                                      env=desktop.clean_env())
                try:
                    pos = wait_marker(desktop.PROMPT, 0, PROMPT_WAIT, vm)
                    print(f"  [INFO] prompt seen; typing {TYPE_COMMAND!r}",
                          flush=True)
                    vm.stdin.write(TYPE_COMMAND.encode() + b"\n")
                    vm.stdin.flush()

                    pos = wait_marker(MAIN_MARKER, pos, MAIN_WAIT, vm)
                    hits["main"] = True
                    print("  [INFO] PLASMA: screen main seen; entering idle",
                          flush=True)

                    inject(vm, F1_KEY, "F1 (enter idle)")
                    pos = wait_marker(IDLE_MARKER, pos, KEY_WAIT, vm)
                    hits["idle"] = True
                    print("  [INFO] PLASMA: screen idle seen; screendump",
                          flush=True)
                    shot_idle = desktop.qmp_screendump(SOCK, PNG_IDLE)

                    # Idle focus starts on "clock"; walk it onto "Search".
                    for _ in range(2):
                        inject(vm, DOWN_KEY, "Down (next idle widget)")
                        pos = wait_marker(FOCUS_SEARCH_MARKER, pos,
                                          KEY_WAIT, vm)
                    hits["search focus"] = True
                    print("  [INFO] idle focus on Search; opening panel",
                          flush=True)

                    inject(vm, ENTER_KEY, "Enter (open Search panel)")
                    pos = wait_marker(SEARCH_OPEN_MARKER, pos, KEY_WAIT, vm)
                    hits["search opened"] = True
                    print(f"  [INFO] PLASMA: search opened; typing "
                          f"{SEARCH_TEXT!r}", flush=True)

                    inject(vm, SEARCH_TEXT.encode(), "search entry text")
                    pos = wait_marker(SEARCH_TEXT_MARKER, pos, KEY_WAIT, vm)
                    hits["search text"] = True
                    print("  [INFO] search text accepted; screendump of the "
                          "open panel", flush=True)
                    shot_search = desktop.qmp_screendump(SOCK, PNG_SEARCH)

                    inject(vm, ESC_KEY, "Esc (close Search panel)")
                    pos = wait_marker(SEARCH_CLOSED_MARKER, pos, KEY_WAIT, vm)
                    hits["search closed"] = True
                    print("  [INFO] PLASMA: search closed; walking idle "
                          "focus onto the Telephone dock button", flush=True)

                    inject(vm, DOWN_KEY, "Down (idle focus Search -> Telephone)")
                    pos = wait_marker(FOCUS_TELEPHONE_MARKER, pos, KEY_WAIT,
                                      vm)
                    inject(vm, ENTER_KEY, "Enter (press Telephone dock)")
                    pos = wait_marker(DOCK_PRESSED_MARKER, pos, KEY_WAIT, vm)
                    hits["dock pressed"] = True
                    inject(vm, ESC_KEY, "Esc (close Telephone stub)")
                    pos = wait_marker(SUBMENU_CLOSED_MARKER, pos, KEY_WAIT,
                                      vm)
                    print("  [INFO] PLASMA: submenu closed; back on idle",
                          flush=True)

                    inject(vm, F2_KEY, "F2 (leave idle)")
                    pos = wait_marker(MAIN_MARKER, pos, KEY_WAIT, vm)
                    hits["main again"] = True
                    print("  [INFO] PLASMA: screen main seen again; "
                          "screendump", flush=True)
                    shot_back = desktop.qmp_screendump(SOCK, PNG_BACK)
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

    text = LOG.read_text(errors="replace") if LOG.exists() else ""

    print("\n== markers")
    row("typed PLASMASHELL.E32 -> 'PLASMA: screen main'", hits["main"])
    row("F1 (\\x1bOP) -> 'PLASMA: screen idle'", hits["idle"])
    row("Down x2 -> 'PLASMA: idle focus Search'", hits["search focus"])
    row("Enter -> 'PLASMA: search opened'", hits["search opened"])
    row(f"type {SEARCH_TEXT!r} -> "
        f"'{SEARCH_TEXT_MARKER.decode()}'", hits["search text"])
    row("Esc -> 'PLASMA: search closed'", hits["search closed"])
    row("Down -> 'PLASMA: idle focus Telephone'; Enter -> "
        f"'{DOCK_PRESSED_MARKER.decode()}' (stub closed back onto idle)",
        hits["dock pressed"])
    row("F2 (\\x1bOQ) -> 'PLASMA: screen main' again", hits["main again"])

    print("\n== screendumps")
    row("QMP screendump while idle", shot_idle, str(PNG_IDLE))
    row("QMP screendump of the open Search panel", shot_search,
        str(PNG_SEARCH))
    row("QMP screendump back on main", shot_back, str(PNG_BACK))

    print("\n== PNG validity")
    ok_idle, d_idle = png_valid(PNG_IDLE)
    row(f"{PNG_IDLE.name} valid", ok_idle, d_idle)
    ok_search, d_search = png_valid(PNG_SEARCH)
    row(f"{PNG_SEARCH.name} valid", ok_search, d_search)
    ok_back, d_back = png_valid(PNG_BACK)
    row(f"{PNG_BACK.name} valid", ok_back, d_back)

    faults = [ln.strip() for ln in text.splitlines()
              if any(k in ln for k in FAULT_KEYS)]
    if faults:
        print(f"  [INFO] fault lines in the serial log: {faults[:3]}")
    row("no FAULT/PANIC lines in the serial log", not faults,
        f"{len(faults)} fault line(s)" if faults else "clean")

    print(f"\nserial log: {LOG}")
    print(f"\n{sum(1 for r in rows if r[0])} PASS, "
          f"{sum(1 for r in rows if not r[0])} FAIL")
    if all(hits.values()) and ok_idle and ok_search and ok_back \
            and not faults:
        print("\nRESULT: PASS (main -> idle -> Search panel opened/text/"
              "closed -> main markers seen; all three PNGs valid)")
        return True
    print("\nRESULT: FAIL")
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="print the plan (staged set, typed command, "
                         "marker/key timeline, screendump paths) and exit 0; "
                         "boot nothing")
    args = ap.parse_args()

    print("== r1_plasma_idle_probe: PLASMASHELL idle enter/leave probe (F1/F2)")
    print(f"ISO      : {desktop.ISO}")
    print(f"shell    : {desktop.PLASMASHELL}")
    print(f"assets   : {desktop.ASSETS_RAW}")
    print(f"outputs  : {PNG_IDLE}")
    print(f"           {PNG_SEARCH}")
    print(f"           {PNG_BACK}")

    if args.dry_run:
        staged = desktop.staged_set()
        print(f"\n-- staged set ({len(staged)} files, via "
              "r1_plasma_desktop_test.staged_set)")
        for label, src, name in staged:
            mark = "" if Path(src).exists() else "  [MISSING]"
            print(f"   {label:52s} -> \\{name}{mark}")
        print("\n-- timeline")
        print(f"   1. boot; wait <= {PROMPT_WAIT}s for "
              f"{desktop.PROMPT.decode()!r}")
        print(f"   2. type {TYPE_COMMAND!r}; wait <= {MAIN_WAIT}s for "
              f"{MAIN_MARKER.decode()!r}")
        print(f"   3. inject F1 (0x{F1_KEY.hex()}); wait <= {KEY_WAIT}s for "
              f"{IDLE_MARKER.decode()!r}")
        print(f"   4. QMP screendump -> {PNG_IDLE}")
        print(f"   5. inject Down (0x{DOWN_KEY.hex()}) x2; wait <= "
              f"{KEY_WAIT}s each for {FOCUS_SEARCH_MARKER.decode()!r}")
        print(f"   6. inject Enter (0x{ENTER_KEY.hex()}); wait <= "
              f"{KEY_WAIT}s for {SEARCH_OPEN_MARKER.decode()!r}")
        print(f"   7. type {SEARCH_TEXT!r}; wait <= {KEY_WAIT}s for "
              f"{SEARCH_TEXT_MARKER.decode()!r}")
        print(f"   8. QMP screendump of the open Search panel -> "
              f"{PNG_SEARCH}")
        print(f"   9. inject Esc (0x{ESC_KEY.hex()}); wait <= {KEY_WAIT}s "
              f"for {SEARCH_CLOSED_MARKER.decode()!r}")
        print(f"   10. inject Down (0x{DOWN_KEY.hex()}); wait <= {KEY_WAIT}s "
              f"for {FOCUS_TELEPHONE_MARKER.decode()!r}")
        print(f"   11. inject Enter (0x{ENTER_KEY.hex()}); wait <= "
              f"{KEY_WAIT}s for {DOCK_PRESSED_MARKER.decode()!r}")
        print(f"   12. inject Esc (0x{ESC_KEY.hex()}); wait <= {KEY_WAIT}s "
              f"for {SUBMENU_CLOSED_MARKER.decode()!r} (back on idle)")
        print(f"   13. inject F2 (0x{F2_KEY.hex()}); wait <= {KEY_WAIT}s for "
              f"{MAIN_MARKER.decode()!r}")
        print(f"   14. QMP screendump -> {PNG_BACK}")
        print("\n-- a real run would additionally:")
        print("   flock " + str(desktop.LOCK.relative_to(desktop.PORT))
              + " for the whole boot (qemu-slot lock)")
        print("   qemu -vga std, QMP unix:" + str(SOCK)
              + ", serial log " + str(LOG))
        print("   exit 0 only if all 8 markers are seen and all 3 PNGs are "
              "valid (signature, > "
              f"{PNG_MIN_BYTES} bytes, Pillow-openable)")
        print("\nRESULT: DRY-RUN (no QEMU launched, nothing booted)")
        return 0

    missing = [p for p in (desktop.ISO, desktop.PLASMASHELL,
                           desktop.ASSETS_RAW) if not p.exists()]
    if missing:
        print(f"\nSKIP: {', '.join(str(m) for m in missing)} does not exist "
              "yet -- the producing step (genuine/desktop build / "
              "make_symbian_assets.py) has not run.  No QEMU boot is "
              "performed.  Re-run this probe once the file(s) exist.")
        return 0
    for tool in ("qemu-system-i386", "mkfs.fat", "mmd", "mcopy", "mdir"):
        if not shutil.which(tool):
            print(f"\nRESULT: FAIL (required tool missing: {tool})")
            return 1
    try:
        import PIL  # noqa: F401
    except Exception as exc:
        print(f"\nRESULT: FAIL (Pillow required for PNG validation: {exc})")
        return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)
    return 0 if boot_probe() else 1


if __name__ == "__main__":
    sys.exit(main())
