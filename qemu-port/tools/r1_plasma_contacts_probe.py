#!/usr/bin/env python3
"""r1_plasma_contacts_probe.py -- PLASMA contacts screen + detail probe.

Reuses r1_plasma_desktop_test as a library (same staging, boot, QMP and
flock machinery as r1_plasma_idle_probe.py).  Boots the same GRUB ISO
headless, types PLASMASHELL.E32 at the C:/> prompt,
waits for `PLASMA: screen main`, then walks the contacts navigation path:

  1. inject Right (\\x1b[C)  -> main-grid highlight moves from Calendar
     (cell 0) to Contacts (cell 1); no marker is printed on a main-grid
     move, so a short settle sleep is used instead
  2. inject Enter (\\r)     -> wait `PLASMA: contacts opened`
     (CPlasmaShell::OpenContacts, iSubSelected = row 0 "Anna")
  3. QMP screendump        -> /tmp/opencode/plasma_contacts.png
  4. inject Down (\\x1b[B)  -> sub-row highlight 0 -> 1 ("Ben"); also
     markerless, settle sleep only
  5. inject Enter (\\r)     -> wait `PLASMA: contact detail Ben`
     (OpenContactDetail) and `PLASMA: contact detail drawn (row=1)`
  6. QMP screendump        -> /tmp/opencode/plasma_contact_detail.png
  7. inject Backspace (0x7f) -> wait `PLASMA: contact detail closed`
     (CloseContactDetail; Esc Esc would do the same)
  8. inject Esc Esc (\\x1b\\x1b) -> CloseSubmenu on SCREEN_CONTACTS ->
     wait `PLASMA: contacts closed` then `PLASMA: screen main`
  9. QMP screendump        -> /tmp/opencode/plasma_contacts_back.png

The whole boot runs under the shared qemu-slot flock (desktop.LOCK) with
this probe's own DISK/FSIMG/SOCK/LOG files so concurrent harnesses never
collide.

--dry-run prints the staged set, the typed command, the marker/key
timeline and the screendump paths, then exits 0 without booting anything.

Exit codes (real run): 0 only if all six marker steps are seen (main ->
contacts opened -> contact detail Ben -> detail closed -> contacts closed
-> main again) and all three PNGs are valid (PNG signature, > 1000 bytes,
Pillow-openable) and the serial log has no FAULT/PANIC lines; 1 on any
miss; 0 on SKIP when the producing step (genuine/desktop build /
make_symbian_assets.py) has not run yet.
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
PNG_CONTACTS = OUTDIR / "plasma_contacts.png"
PNG_DETAIL = OUTDIR / "plasma_contact_detail.png"
PNG_BACK = OUTDIR / "plasma_contacts_back.png"
SOCK = OUTDIR / "plasma_contacts.qmp.sock"
DISK = OUTDIR / "plasma_contacts.img"
FSIMG = OUTDIR / "plasma_contacts_fs.img"
LOG = OUTDIR / "plasma_contacts.log"

TYPE_COMMAND = "PLASMASHELL.E32"        # bare FAT name at the C:/> prompt
MAIN_MARKER = desktop_PLASMA_MAIN = b"PLASMA: screen main"

# Keys (same decoder conventions as r1_plasma_idle_probe.py).
RIGHT_KEY = b"\x1b[C"      # main grid: next cell (Calendar -> Contacts)
DOWN_KEY = b"\x1b[B"       # contacts list: next row
ENTER_KEY = b"\r"          # open the highlighted cell / contacts row
BACKSPACE_KEY = b"\x7f"    # close the contact detail panel (8/127 both work)
ESC_KEY = b"\x1b\x1b"      # Esc Esc: a lone Esc byte is swallowed by the
                           # decoder until the next key arrives, so double it

# Markers, exact RDebug::Printf strings from
# genuine/desktop/src/plasma_shell.cpp:
#   1949  "PLASMA: contacts opened"          (OpenContacts, main cell 1)
#   1966  "PLASMA: contact detail %s"        (OpenContactDetail, row name)
#   2272  "PLASMA: contact detail drawn (row=%d)"
#   1977  "PLASMA: contact detail closed"    (CloseContactDetail)
#   1894  "PLASMA: contacts closed"          (CloseSubmenu on SCREEN_CONTACTS)
#   1903  "PLASMA: screen main"              (back at the main grid)
CONTACTS_OPEN_MARKER = b"PLASMA: contacts opened"
CONTACT_DETAIL_OPEN_MARKER = b"PLASMA: contact detail Ben"
CONTACT_DETAIL_DRAWN_MARKER = b"PLASMA: contact detail drawn (row=1)"
CONTACT_DETAIL_CLOSED_MARKER = b"PLASMA: contact detail closed"
CONTACTS_CLOSED_MARKER = b"PLASMA: contacts closed"
MAIN_AGAIN_MARKER = b"PLASMA: screen main"

PROMPT_WAIT = desktop.PROMPT_WAIT       # boot chain -> C:/> (VBE boot is slow)
MAIN_WAIT = desktop.PLASMA_WAIT         # typed command -> screen main
KEY_WAIT = 30.0                         # injected key -> transition marker
SETTLE_SLEEP = 1.0                      # markerless grid/row move settle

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
            colours = len(im.convert("RGB").getcolors(maxcolors=1 << 24)
                          or [])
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
    """Real run. Returns True only if all markers hit and PNGs are valid."""
    # Point the library's staging/boot globals at this probe's own files
    # (the same trick r1_plasma_idle_probe.py uses).
    desktop.DISK, desktop.FSIMG, desktop.SOCK = DISK, FSIMG, SOCK
    staged = desktop.staged_set()
    for p in (LOG, SOCK, PNG_CONTACTS, PNG_DETAIL, PNG_BACK):
        if p.exists():
            p.unlink()

    print("== staging the FAT disk (r1_plasma_desktop_test.stage_disk)")
    if not desktop.stage_disk(staged):
        row("staged disk built", False, "stage_disk failed")
        return False

    hits = {
        "main": False,
        "contacts_opened": False,
        "detail_opened": False,
        "detail_drawn": False,
        "detail_closed": False,
        "contacts_closed": False,
        "main_again": False,
    }
    shot_contacts = shot_detail = shot_back = False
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
                    print("  [INFO] PLASMA: screen main seen; moving the "
                          "main-grid highlight to Contacts (cell 1)",
                          flush=True)

                    # Main-grid moves print no marker; settle, then open.
                    inject(vm, RIGHT_KEY, "Right (main cell Calendar -> "
                                          "Contacts)")
                    time.sleep(SETTLE_SLEEP)
                    inject(vm, ENTER_KEY, "Enter (open Contacts cell)")
                    pos = wait_marker(CONTACTS_OPEN_MARKER, pos, KEY_WAIT,
                                      vm)
                    hits["contacts_opened"] = True
                    print("  [INFO] PLASMA: contacts opened; screendump "
                          "of the contacts list", flush=True)
                    shot_contacts = desktop.qmp_screendump(SOCK,
                                                           PNG_CONTACTS)

                    # Contacts list opens with row 0 (Anna) highlighted;
                    # walk down to row 1 (Ben) so the detail assert pins a
                    # real navigation move, not the default selection.
                    inject(vm, DOWN_KEY, "Down (contacts row 0 -> 1)")
                    time.sleep(SETTLE_SLEEP)
                    inject(vm, ENTER_KEY, "Enter on contacts row (Ben)")
                    pos = wait_marker(CONTACT_DETAIL_OPEN_MARKER, pos,
                                      KEY_WAIT, vm)
                    hits["detail_opened"] = True
                    pos = wait_marker(CONTACT_DETAIL_DRAWN_MARKER, pos,
                                      KEY_WAIT, vm)
                    hits["detail_drawn"] = True
                    print("  [INFO] contact detail open on row 1 (Ben); "
                          "screendump", flush=True)
                    shot_detail = desktop.qmp_screendump(SOCK, PNG_DETAIL)

                    inject(vm, BACKSPACE_KEY,
                           "Backspace (close contact detail)")
                    pos = wait_marker(CONTACT_DETAIL_CLOSED_MARKER, pos,
                                      KEY_WAIT, vm)
                    hits["detail_closed"] = True
                    print("  [INFO] detail closed, back on the contacts "
                          "list; closing contacts", flush=True)

                    inject(vm, ESC_KEY, "Esc (close contacts screen)")
                    pos = wait_marker(CONTACTS_CLOSED_MARKER, pos,
                                      KEY_WAIT, vm)
                    hits["contacts_closed"] = True
                    pos = wait_marker(MAIN_AGAIN_MARKER, pos, KEY_WAIT, vm)
                    hits["main_again"] = True
                    print("  [INFO] contacts closed, back on the main "
                          "grid; screendump", flush=True)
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
    row("Right + Enter on main grid -> 'PLASMA: contacts opened'",
        hits["contacts_opened"])
    row("Down + Enter on row -> "
        f"'{CONTACT_DETAIL_OPEN_MARKER.decode()}'",
        hits["detail_opened"])
    row("detail panel drawn -> "
        f"'{CONTACT_DETAIL_DRAWN_MARKER.decode()}'",
        hits["detail_drawn"])
    row("Backspace -> 'PLASMA: contact detail closed'",
        hits["detail_closed"])
    row("Esc -> 'PLASMA: contacts closed'", hits["contacts_closed"])
    row("back at 'PLASMA: screen main'", hits["main_again"])

    print("\n== screendumps")
    row("QMP screendump of the contacts list", shot_contacts,
        str(PNG_CONTACTS))
    row("QMP screendump of the contact detail panel", shot_detail,
        str(PNG_DETAIL))
    row("QMP screendump back on the main grid", shot_back, str(PNG_BACK))

    print("\n== PNG validity")
    ok_contacts, d_contacts = png_valid(PNG_CONTACTS)
    row(f"{PNG_CONTACTS.name} valid", ok_contacts, d_contacts)
    ok_detail, d_detail = png_valid(PNG_DETAIL)
    row(f"{PNG_DETAIL.name} valid", ok_detail, d_detail)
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
    if all(hits.values()) and ok_contacts and ok_detail and ok_back \
            and not faults:
        print("\nRESULT: PASS (contacts opened -> row detail open/drawn/"
              "closed -> contacts closed -> main; all three PNGs valid, "
              "log clean)")
        return True
    print("\nRESULT: FAIL")
    return False


def main():
    ap = argparse.ArgumentParser(
        description="PLASMA contacts screen + contact-detail probe "
                    "(boot PLASMASHELL.E32, open Contacts from the main "
                    "grid, open/close a contact detail, assert markers, "
                    "screendumps)")
    ap.add_argument(
        "--dry-run", action="store_true",
        help="print the staged set, typed command, marker/key timeline "
             "and screendump paths, then exit 0 (boots nothing)")
    args = ap.parse_args()

    print("== r1_plasma_contacts_probe: PLASMA contacts + detail probe")
    print(f"ISO      : {desktop.ISO}")
    print(f"shell    : {desktop.PLASMASHELL}")
    print(f"assets   : {desktop.ASSETS_RAW}")
    print(f"outputs  : {PNG_CONTACTS}")
    print(f"           {PNG_DETAIL}")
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
        print(f"   3. inject Right (0x{RIGHT_KEY.hex()}) then Enter "
              f"(0x{ENTER_KEY.hex()}); wait <= {KEY_WAIT}s for "
              f"{CONTACTS_OPEN_MARKER.decode()!r}")
        print(f"   4. QMP screendump -> {PNG_CONTACTS}")
        print(f"   5. inject Down (0x{DOWN_KEY.hex()}), then Enter -> "
              f"wait for "
              f"{CONTACT_DETAIL_OPEN_MARKER.decode()!r} and "
              f"{CONTACT_DETAIL_DRAWN_MARKER.decode()!r}")
        print(f"   6. QMP screendump -> {PNG_DETAIL}")
        print(f"   7. inject Backspace (0x{BACKSPACE_KEY.hex()}); wait "
              f"<= {KEY_WAIT}s for "
              f"{CONTACT_DETAIL_CLOSED_MARKER.decode()!r}")
        print(f"   8. inject Esc Esc (0x{ESC_KEY.hex()}); wait <= "
              f"{KEY_WAIT}s for {CONTACTS_CLOSED_MARKER.decode()!r} "
              f"then {MAIN_AGAIN_MARKER.decode()!r}")
        print(f"   9. QMP screendump -> {PNG_BACK}")
        print("\n-- a real run would additionally:")
        print("   flock "
              + str(desktop.LOCK.relative_to(desktop.PORT))
              + " for the whole boot (qemu-slot lock)")
        print("   qemu -vga std, QMP unix:" + str(SOCK)
              + ", serial log " + str(LOG))
        print("   exit 0 only if all marker steps are seen, all three "
              f"PNGs are valid (signature, > {PNG_MIN_BYTES} bytes, "
              "Pillow-openable) and the log has no FAULT/PANIC lines")
        print("\nRESULT: DRY-RUN (no QEMU launched, nothing booted)")
        return 0

    missing = [p for p in (desktop.ISO, desktop.PLASMASHELL,
                           desktop.ASSETS_RAW) if not p.exists()]
    if missing:
        print(f"\nSKIP: {', '.join(str(m) for m in missing)} does not "
              "exist yet -- the producing step (genuine/desktop build / "
              "make_symbian_assets.py) has not run yet. No QEMU boot "
              "performed. Re-run this probe once the file(s) exist.")
        return 0
    for tool in ("qemu-system-i386", "mkfs.fat", "mmd", "mcopy", "mdir"):
        if not shutil.which(tool):
            print(f"\nRESULT: FAIL (required tool missing: {tool})")
            return 1
    try:
        import PIL  # noqa: F401
    except Exception as exc:
        print(f"\nRESULT: FAIL (Pillow required for PNG validation: "
              f"{exc})")
        return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)
    return 0 if boot_probe() else 1


if __name__ == "__main__":
    sys.exit(main())
