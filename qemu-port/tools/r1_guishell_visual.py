#!/usr/bin/env python3
"""r1_guishell_visual.py -- screendump of the E32 desktop shell on the VBE LFB.

Boots build/kernfull.elf with QEMU's standard VGA (Bochs VBE DISPI) plus QMP,
stages GUISHELL.E32 (the PE2 desktop shell) and the genuine EUSER.DLL on the
same FAT32 disk geometry as tools/r1_guishell_test.py, types `vbe 118` and then
`guishell` at the kernel shell, waits for the GUI serial markers and takes a
QMP screendump.

What is on screen: GUISHELL paints a DESKTOP through the genuine EWSRV console
(session/window ops in console CELLS): dark blue background, a title bar with
"EKA2 PC OS DESKTOP", three bordered windows (FILES / SYSTEM / ABOUT), a
taskbar with "EKA2 DESKTOP READY", then a green LIVE indicator in a second
frame.  Genuine EWSRV/SCDV rasterise those cells straight into the VBE LFB.

This is an E32 DESKTOP SHELL test drawing on the VBE linear framebuffer.  It is
NOT the genuine S60 AvKon/AknDesCb UI, not WSERV's window server composites and
not a single Symbian UI control -- only E32 user-side console drawing.

Usage (from qemu-port/):
  env -u LD_LIBRARY_PATH -u R1_FS_CHANNEL python3 tools/r1_guishell_visual.py
Exit 0 = markers seen and the paint found in the screendump; 1 = a FAIL.

The run takes flock(qemu-port/.sybian/qemu-slot.lock) itself and runs QEMU with
LD_LIBRARY_PATH and R1_FS_CHANNEL removed, so no outer lock wrapper is needed.

Two details this harness has to respect, both read out of the kernel sources:

  * `vbe 118` is a NO-OP at boot: display_set_mode() returns KErrNone without
    re-programming DISPI when gMode already equals the requested mode, and 0x118
    is the boot default (qemu_display.cpp:285).  The switch that actually
    matters happens in the exec path -- kern_shell.cpp EnsureVbeGraphics()
    (DispiWrite XRes/YRes/Bpp + LFB enable) runs for a graphical image, so
    launching `guishell` is what puts the LFB on the scanout.
  * The shot must be taken on `GUI: desktop drawn`, not after `GUI: DONE`: when
    the child dies the reap path calls VgaInit() (kern_shell.cpp:2653) and
    repaints the shell console over the LFB, erasing the desktop.
"""
import argparse
import fcntl
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
PORT = TOOLS.parent
KERNEL = PORT / "build" / "kernfull.elf"
E32 = PORT / "build" / "user" / "GUISHELL.E32"
EUSER = PORT / "EUSER.DLL"
# GUISHELL talks to the GENUINE window server over !E32WindowServer, so EWSRV
# has to be present.  Staged under its genuine FAT name, it is auto-started by
# GenuineBootLaunch() during Init3 -- before the shell prompt.  Without it
# guishell dies at ws_open (exec128 SessionCreate r=-1, "GUI: ws_open
# r=4294967295"), which is what tools/r1_guishell_test.py does today.
EWSRV = PORT / "genuine" / "build" / "EWSRV.E32"
LOCK = PORT / ".sybian" / "qemu-slot.lock"

OUTDIR = Path("/tmp/opencode")
DISK = OUTDIR / "guishell_visual.img"
FSIMG = OUTDIR / "guishell_visual_fs.img"
LOG = OUTDIR / "guishell_visual.log"
PNG = OUTDIR / "guishell_visual.png"        # the desktop, shot on paint
LIVE_PNG = OUTDIR / "guishell_visual_live.png"   # the animated second frame
SOCK = OUTDIR / "guishell_visual.qmp.sock"

DISK_MB = 32
PART_LBA = 2048
PART_SECTORS = 16384          # 8 MiB FAT32, the r1_guishell_test.py geometry
OFFSET = PART_LBA * 512

PROMPTS = (b"C:/> ", b"EKA2> ")

# `vbe 118` reprograms DISPI only if the mode is not already current; against
# the boot default (0x118) it just calls display_info(), which prints
# "display: framebuffer LFB=... mode=0x118 ...".  Accept either answer.
VBE_MARKERS = (b"VBE: SWITCH OK mode=0x118", b"mode=0x118")

# Boot-time genuine EWSRV startup (tools/r1_genuine_ewsrv_test.py:44-50).
EWSRV_MARKERS = (
    b"EWSRV: genuine window server starting",
    b"EWSRV: E32Main entered (genuine ws_main.cpp)",
    b"EWSRV: WINSERVER IPC server started",
    b"EWSRV: CScreenDriver::New() ok",
    b"EWSRV: entering active scheduler (window server READY)",
)

# The markers the CURRENT guishell.c emits (user/guishell.c:218-282).  The list
# in r1_guishell_test.py is stale: `GUI: framebase=`, `GUI: pixel readback` and
# `execs 249/250/251` belonged to the retired winsrv slow-exec shim and are not
# in the built image (`strings build/user/GUISHELL.E32` confirms).
GUI_MARKERS = (
    b"GUI: D5 e32 desktop shell start",
    b"GUI: ws_open r=0",
    b"GUI: screen r=0 ",
    b"GUI: window_create r=0",
    b"GUI: desktop drawn",
    b"GUI: 3 windows",
    b"GUI: mouse x=",
    b"GUI: animation frame drawn",
    b"GUI: DONE",
)
PROMPT_WAIT = 90.0
EWSRV_WAIT = 45.0
GUI_WAIT = 40.0
SHOT_SETTLE = 0.0      # the desktop pixels are already on screen at the marker
FAULT_KEYS = ("Exc ", "PanicKernExec", "FAULT:", "KERN 4", "KERN-4",
              "HEAP CORRUPTED", "Panic ", "MMU #PF")

rows = []              # (ok, name, detail)


def row(name, ok, detail=""):
    rows.append((bool(ok), name, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f": {detail}" if detail else ""), flush=True)
    return ok


def note(name, detail=""):
    print(f"  [INFO] {name}" + (f": {detail}" if detail else ""), flush=True)


def sh(*args, **kw):
    print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    return subprocess.run([str(a) for a in args], **kw)


def clean_env():
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "R1_FS_CHANNEL"):
        env.pop(k, None)
    return env


# --- qemu-slot self-lock -----------------------------------------------------
def take_lock(wait=300.0):
    """flock(qemu-port/.sybian/qemu-slot.lock) so we never race a QEMU peer."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    handle = open(LOCK, "a+")
    deadline = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            print(f"== holding {LOCK}", flush=True)
            return handle
        except BlockingIOError:
            if time.monotonic() > deadline:
                handle.close()
                raise SystemExit(f"qemu slot busy after {wait:.0f}s: {LOCK}")
            time.sleep(0.5)


# --- FAT32 boot disk with GUISHELL.E32 + EUSER.DLL --------------------------
def stage_disk():
    print(f"== building {DISK} ({DISK_MB} MB, FAT32 partition at LBA "
          f"{PART_LBA})", flush=True)
    for src in (E32, EUSER, EWSRV):
        if not src.exists():
            raise SystemExit(f"missing {src} (build it first)")
    for p in (DISK, FSIMG):
        if p.exists():
            p.unlink()
    with open(DISK, "wb") as f:
        f.truncate(DISK_MB * 1024 * 1024)
    with open(FSIMG, "wb") as f:
        f.truncate(PART_SECTORS * 512)
    sh("mkfs.fat", "-F", "32", FSIMG, check=True, stdout=subprocess.DEVNULL)
    # 8.3 short name "guishell" is exactly 8 chars: the shell's FatReadPath
    # matches it directly, so no rename is needed.  EWSRV.E32 keeps its genuine
    # name so GenuineBootLaunch() picks it up at boot.
    for src, name in ((EWSRV, "EWSRV.E32"), (E32, "guishell"),
                      (EUSER, "EUSER.DLL")):
        sh("mcopy", "-i", FSIMG, src, f"::{name}", check=True,
           stdout=subprocess.DEVNULL)
    with open(FSIMG, "rb") as f:
        fat = f.read()
    entry = (bytes([0x80, 0x00, 0x02, 0x00, 0x0C, 0x00, 0x02, 0x00])
             + PART_LBA.to_bytes(4, "little")
             + PART_SECTORS.to_bytes(4, "little"))
    mbr = bytearray(512)
    mbr[446:462] = entry
    mbr[510], mbr[511] = 0x55, 0xAA
    with open(DISK, "r+b") as f:
        f.seek(OFFSET)
        f.write(fat)
        f.seek(0)
        f.write(mbr)
    out = sh("mdir", "-i", f"{DISK}@@{OFFSET}", "::", check=True,
             capture_output=True, text=True)
    norm = "".join(out.stdout.lower().split()).replace(".", "")
    for want in ("ewsrve32", "guishell", "euserdll"):
        if want not in norm:
            raise SystemExit(f"disk staging failed ({want} missing):\n"
                             f"{out.stdout}")
    note("disk contents verified (EWSRV.E32, guishell, EUSER.DLL)")


# --- QMP screendump (tools/r1_fbblit_test.py:113-160 pattern) ---------------
def qmp_screendump(png, sock_path=SOCK):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and not sock_path.exists():
        time.sleep(0.2)
    if not sock_path.exists():
        print("  [WARN] QMP socket never appeared", flush=True)
        return False
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(15)
        s.connect(str(sock_path))
        f = s.makefile("rwb")
        f.readline()                                    # QMP greeting
        f.write(b'{"execute":"qmp_capabilities"}\n')
        f.flush()
        f.readline()
        if png.exists():
            png.unlink()
        f.write((f'{{"execute":"screendump","arguments":{{"filename":"{png}",'
                 f'"format":"png"}}}}\n').encode())
        f.flush()
        for _ in range(60):
            line = f.readline()
            if not line or b"return" in line or b"error" in line.lower():
                break
        f.close()
        s.close()
    except OSError as exc:
        print(f"  [WARN] QMP screendump failed: {exc}", flush=True)
        return False
    for _ in range(40):
        if png.exists() and png.stat().st_size > 1000:
            return True
        time.sleep(0.15)
    return png.exists() and png.stat().st_size > 1000


# --- pixel analysis of the scanout ------------------------------------------
def analyse(png):
    """Colour histogram + extent of the painted content on the real scanout."""
    try:
        from PIL import Image
    except Exception as exc:
        return None, f"PIL unavailable: {exc}"
    try:
        im = Image.open(png).convert("RGB")
    except Exception as exc:
        return None, f"cannot open {png}: {exc}"
    w, h = im.size
    px = im.load()
    hist = Counter()
    for y in range(h):
        for x in range(w):
            hist[px[x, y]] += 1
    total = w * h
    dominant, dom_n = hist.most_common(1)[0]
    bright = 0
    bx0, by0, bx1, by1 = w, h, -1, -1
    x0, y0, x1, y1 = w, h, -1, -1
    for y in range(h):
        for x in range(w):
            c = px[x, y]
            if c[0] > 200 and c[1] > 200 and c[2] > 200:
                bright += 1
                # Furniture bbox: the borders/glyphs the shell actually drew.
                if x < bx0: bx0 = x
                if x > bx1: bx1 = x
                if y < by0: by0 = y
                if y > by1: by1 = y
            if c != dominant:
                if x < x0: x0 = x
                if x > x1: x1 = x
                if y < y0: y0 = y
                if y > y1: y1 = y
    stats = {
        "size": (w, h),
        "total": total,
        "distinct": len(hist),
        "dominant": dominant,
        "dominant_pct": round(100.0 * dom_n / total, 1),
        "bright": bright,
        "bbox": (x0, y0, x1, y1) if x1 >= 0 else None,
        "furniture": (bx0, by0, bx1, by1) if bx1 >= 0 else None,
        "top": [(c, round(100.0 * n / total, 1)) for c, n in hist.most_common(6)],
    }
    if stats["furniture"]:
        fx0, fy0, fx1, fy1 = stats["furniture"]
        stats["span_w_pct"] = round(100.0 * (fx1 - fx0 + 1) / w, 1)
        stats["span_h_pct"] = round(100.0 * (fy1 - fy0 + 1) / h, 1)
    else:
        stats["span_w_pct"] = stats["span_h_pct"] = 0.0
    return stats, ""


def hexc(c):
    return "#%02x%02x%02x" % c if c else "?"


def check_pixels(stats):
    """Evidence gates: a real screendump with real guest paint in it."""
    if not stats:
        return []
    out = []
    w, h = stats["size"]
    out.append(row("screendump geometry 1024x768", (w, h) == (1024, 768),
                   f"{w}x{h}"))
    out.append(row("screendump painted, not a black/uniform screen",
                   stats["dominant"] != (0, 0, 0) and stats["distinct"] >= 3
                   and stats["bbox"] is not None,
                   f"dominant {hexc(stats['dominant'])} "
                   f"{stats['dominant_pct']}%, "
                   f"{stats['distinct']} distinct colours"))
    out.append(row("glyph pixels present (text really rasterised)",
                   stats["bright"] > 1000,
                   f"{stats['bright']} near-white px"))
    return out


# --- serial helpers ---------------------------------------------------------
def wait_for(path, needles, pos, timeout):
    if isinstance(needles, bytes):
        needles = (needles,)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            data = path.read_bytes()[pos:]
        except OSError:
            data = b""
        for needle in needles:
            i = data.find(needle)
            if i >= 0:
                return pos + i + len(needle)
        time.sleep(0.1)
    raise RuntimeError(f"serial log missing {needles!r} (see {path})")


def qemu_argv():
    return [
        "qemu-system-i386", "-M", "q35", "-m", "128",
        "-netdev", "user,id=n0", "-device", "e1000,netdev=n0",
        "-audiodev", "none,id=a0", "-device", "AC97,audiodev=a0",
        "-vga", "std",                       # Bochs VBE DISPI -> real LFB
        "-display", "none", "-serial", "stdio",
        "-kernel", str(KERNEL),
        "-drive", f"file={DISK},format=raw,snapshot=on,if=none,id=d0",
        "-device", "ich9-ahci,id=sata",
        "-device", "ide-hd,drive=d0,bus=sata.0",
        "-qmp", f"unix:{SOCK},server,nowait",
        "-monitor", "none", "-no-reboot",
    ]


def boot_type_and_shoot():
    """Boot, `vbe 118`, `guishell`, screendump on paint.  Lock held."""
    for p in (LOG, SOCK, PNG, LIVE_PNG):
        if p.exists():
            p.unlink()
    shots = {}
    print(f"== booting {KERNEL} with -vga std + QMP {SOCK.name}", flush=True)
    with open(LOG, "wb") as lf:
        vm = subprocess.Popen(qemu_argv(), stdin=subprocess.PIPE, stdout=lf,
                              stderr=subprocess.STDOUT, env=clean_env())
        try:
            # This kernel's boot chain (variant/e32load.cpp:3140-3165) does NOT
            # probe EWSRV.E32: its list is EFILE/EFSRV/ESTART/E32STRT/FBSERV/
            # WSERV/ESHELL, because upstream EWSRV is the ECONS console server,
            # while genuine/ewsrv is the ws_main.cpp server on
            # !E32WindowServer.  Start it from the shell instead -- the same
            # fallback tools/r1_genuine_ewsrv_test.py uses.
            pos = wait_for(LOG, PROMPTS, 0, PROMPT_WAIT)
            note("shell prompt seen")

            vm.stdin.write(b"vbe 118\n")
            vm.stdin.flush()
            try:
                pos = wait_for(LOG, VBE_MARKERS, pos, 15.0)
                note("vbe 118 answered")
            except (RuntimeError, OSError) as exc:
                # Expected: 0x118 is the boot default, so this is the no-op
                # path.  EnsureVbeGraphics() on the guishell exec does the real
                # DISPI programming.
                note("vbe 118 printed no switch line (already 0x118)", str(exc))

            # UPPERCASE on purpose: IsEwsrvProcess() (e32load.cpp:2632) is a
            # case-sensitive "EWSRV" prefix test, and the shell keeps the name
            # as typed.  Lowercase `ewsrv` leaves EWSRV classified as the
            # file-server image (it shares uid3 0x100000bf), which makes it
            # claim the single file-server slot -- and then the guishell launch
            # is refused with "single-owner: guishell uid3=100000bf already
            # running or !FileServer published".
            vm.stdin.write(b"EWSRV.E32\n")
            vm.stdin.flush()
            ewsrv_ready = True
            for marker in EWSRV_MARKERS:
                try:
                    pos = wait_for(LOG, marker, pos, EWSRV_WAIT)
                except (RuntimeError, OSError) as exc:
                    ewsrv_ready = False
                    print(f"  [WARN] {exc}", flush=True)
                    break
            note("genuine EWSRV window server "
                 + ("READY" if ewsrv_ready else "did NOT reach READY"))

            vm.stdin.write(b"guishell\n")
            vm.stdin.flush()
            pos = wait_for(LOG, b"GUI: desktop drawn", pos, GUI_WAIT)
            time.sleep(SHOT_SETTLE)
            shots["desktop"] = qmp_screendump(PNG)
            note("screendump at `GUI: desktop drawn`",
                 f"{PNG} ({PNG.stat().st_size} B)"
                 if PNG.exists() else str(PNG))

            for marker in (b"GUI: 3 windows",):
                pos = wait_for(LOG, marker, pos, GUI_WAIT)
            try:
                pos = wait_for(LOG, b"GUI: animation frame drawn", pos,
                               GUI_WAIT)
                shots["live"] = qmp_screendump(LIVE_PNG)
                note("screendump at `GUI: animation frame drawn`",
                     f"{LIVE_PNG} ({LIVE_PNG.stat().st_size} B)"
                     if LIVE_PNG.exists() else str(LIVE_PNG))
            except (RuntimeError, OSError) as exc:
                print(f"  [WARN] {exc}", flush=True)
            try:
                pos = wait_for(LOG, b"GUI: DONE", pos, GUI_WAIT)
                note("GUI: DONE seen (no shot after it: the reap repaints "
                     "the console over the LFB)")
            except (RuntimeError, OSError) as exc:
                print(f"  [WARN] {exc}", flush=True)
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
    text = LOG.read_text(errors="replace") if LOG.exists() else ""
    return text, shots


def parse_cells(text):
    """`GUI: screen r=0 128x76 cells` -> (128, 76), or None if 0x0/unreported."""
    for line in text.splitlines():
        if "GUI: screen r=" in line and "cells" in line:
            tail = line.split("GUI: screen r=")[1].split()
            for tok in tail:
                if "x" in tok and tok.replace("x", "").isdigit():
                    a, bb = tok.split("x")
                    if int(a) > 0 and int(bb) > 0:
                        return int(a), int(bb)
    return None


def main():
    global KERNEL, LOG, PNG, LIVE_PNG
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kernel", default=str(KERNEL))
    ap.add_argument("--log", default=str(LOG))
    ap.add_argument("--png", default=str(PNG))
    args = ap.parse_args()
    KERNEL, LOG, PNG = Path(args.kernel), Path(args.log), Path(args.png)
    LIVE_PNG = PNG.with_name(PNG.stem + "_live.png")

    print("== r1_guishell_visual: E32 desktop shell on the VBE LFB")
    print(f"   kernel: {KERNEL}")
    print(f"   e32   : {E32}")
    print("   NOTE: E32 desktop shell drawn by the genuine EWSRV console into "
          "the VBE LFB.")
    print("         NOT the S60 AvKon UI, not WSERV compositing, not a Symbian "
          "control.")
    if not KERNEL.exists():
        print(f"\nRESULT: FAIL (kernel missing: {KERNEL})")
        return 1
    for tool in ("qemu-system-i386", "mkfs.fat", "mcopy", "mdir"):
        if not shutil.which(tool):
            print(f"\nRESULT: FAIL (required tool missing: {tool})")
            return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)
    lock = take_lock()
    try:
        stage_disk()
        text, shots = boot_type_and_shoot()
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()

    gui_lines = [ln.strip() for ln in text.splitlines() if "GUI: " in ln]
    print("\n== serial GUI markers")
    for ln in gui_lines:
        print("   ", ln)
    if not gui_lines:
        print("    (none)")

    print("\n== results")
    row("serial: GUI markers captured", bool(gui_lines),
        f"{len(gui_lines)} lines")
    for marker in EWSRV_MARKERS:
        row(f"serial: {marker.decode()}", marker.decode() in text)
    for marker in GUI_MARKERS:
        row(f"serial: {marker.decode()}", marker.decode() in text)
    row("serial: no `GUI: FAIL server not ready`",
        "GUI: FAIL server not ready" not in text)
    row("serial: mouse readback reached EWSRV (x=/y= present)",
        "GUI: mouse x=" in text and " y=" in text,
        next((ln for ln in gui_lines if "mouse x=" in ln), ""))
    faults = [ln for ln in text.splitlines()
              if any(k in ln for k in FAULT_KEYS)]
    row("no exception/panic in log", not faults,
        faults[0][:120] if faults else "")

    cells = parse_cells(text)
    note("EWSRV console geometry reported by EConsoleScreenSize",
         f"{cells[0]}x{cells[1]} cells" if cells else
         "r=0 but 0x0 cells -- guishell fell back to 126x74")
    stats, err = analyse(PNG)
    if err:
        print(f"  [WARN] {err}", flush=True)
    check_pixels(stats)
    row("screendump PNG on disk",
        bool(shots.get("desktop") and PNG.exists()),
        f"{PNG} ({PNG.stat().st_size} bytes)" if PNG.exists() else str(PNG))
    if stats:
        print("\n== screendump colour histogram")
        for c, pct in stats["top"]:
            print(f"    {hexc(c)}  rgb{c}  {pct}%")
        if stats["furniture"]:
            print(f"== drawn furniture bbox {stats['furniture']} "
                  f"({stats['span_w_pct']}% of width, "
                  f"{stats['span_h_pct']}% of height)")

    # The desktop layout is reported separately from the evidence gates: a real
    # screendump of real E32 painting can be produced even when guishell paints
    # at the wrong cell scale.
    layout_ok = bool(stats and stats["span_w_pct"] > 90.0
                     and stats["span_h_pct"] > 90.0)
    layout = "OK" if layout_ok else "BROKEN"
    if stats and not layout_ok:
        layout += (f" -- content occupies only {stats['span_w_pct']}%x"
                   f"{stats['span_h_pct']}% of the screen from the top-left; "
                   f"guishell painted on its 126x74-cell fallback against the "
                   f"real console grid, so the frame is clipped and scrolling "
                   f"carries it off screen")
    live_stats = None
    if LIVE_PNG.exists():
        live_stats, _ = analyse(LIVE_PNG)
    if live_stats:
        live = (f"dominant {hexc(live_stats['dominant'])}, "
                f"{live_stats['distinct']} colours")
        if live_stats["dominant"] == (0, 0, 0):
            live += " -- the later frame is BLACK: the console scrolled the " \
                    "desktop away"
        note(f"later animation frame {LIVE_PNG.name}", live)

    print(f"\nserial log: {LOG}")
    print(f"PNG       : {PNG}")
    if LIVE_PNG.exists():
        print(f"PNG live  : {LIVE_PNG}")
    ok = all(ok for ok, _, _ in rows)
    print("RESULT:", "PASS" if ok else "FAIL")
    print("LAYOUT:", layout)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
