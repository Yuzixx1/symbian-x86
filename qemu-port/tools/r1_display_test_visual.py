#!/usr/bin/env python3
"""r1_display_test_visual.py -- visual proof of the kernel VBE framebuffer.

Boots build/kernfull.elf with QEMU's standard VGA (Bochs VBE DISPI), waits for
the kernel shell prompt and drives `vbe 115`, `vbe 118`, `display test`
(variant/kern_shell.cpp:1722/1729 -> variant/qemu_display.cpp display_test()).
The kernel enables 1024x768x32, clears the LFB blue, draws a green border and the
white "EKA2 GUI READY" banner, reads pixels straight back out of VRAM and prints
the DISPLAY TEST lines.  A QMP screendump then shows the same pixels on screen.

This is the KERNEL DISPLAY SELF-TEST: no E32 app, no WSERV, no S60 UI.

Usage (from qemu-port/):
  env -u LD_LIBRARY_PATH -u R1_FS_CHANNEL python3 tools/r1_display_test_visual.py
Exit 0 = the paint was seen both in serial and in the screendump; 1 = a FAIL.

The run takes flock(qemu-port/.sybian/qemu-slot.lock) itself and runs QEMU with
LD_LIBRARY_PATH and R1_FS_CHANNEL removed, so no outer lock wrapper is needed.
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
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
PORT = TOOLS.parent
KERNEL = PORT / "build" / "kernfull.elf"
LOCK = PORT / ".sybian" / "qemu-slot.lock"

OUTDIR = Path("/tmp/opencode")
DISK = OUTDIR / "display_test_visual.img"
FSIMG = OUTDIR / "display_test_visual_fs.img"
LOG = OUTDIR / "display_test_visual.log"
PNG = OUTDIR / "display_test_visual.png"
SOCK = OUTDIR / "display_test_visual.qmp.sock"

DISK_MB = 32
PART_LBA = 2048
PART_SECTORS = 16384          # 8 MiB FAT32, the r1_fbblit_test.py geometry
OFFSET = PART_LBA * 512

PROMPTS = (b"C:/> ", b"EKA2> ")
# The shell parks the DISPI LFB at boot (kern_shell.cpp VgaForceText3), and
# display_init() is idempotent on gReady, so `display test` alone paints VRAM
# that QEMU is not scanning out -- the first run of this harness proved that
# (serial OK, but a black 720x400 text-mode screendump).  A `vbe` switch is the
# only shell path that re-programs DISPI for real (display_set_mode ->
# DispiProgram), so bounce 0x115 -> 0x118 first and the paint lands on screen.
STEPS = (
    ("vbe 115", (b"VBE: SWITCH OK mode=0x115",)),
    ("vbe 118", (b"VBE: SWITCH OK mode=0x118",)),
    ("display test", (
        b"DISPLAY TEST: cleared blue",
        b"DISPLAY TEST: pixel readback",
        b"DISPLAY TEST: EKA2-GUI-READY framebuffer OK",
    )),
)
MARKERS = (
    b"DISPLAY TEST: cleared blue",
    b"DISPLAY TEST: pixel readback",
    b"DISPLAY TEST: EKA2-GUI-READY framebuffer OK",
)
PROMPT_WAIT = 90.0     # boot chain -> kernel shell prompt (VBE boot is slower)
TEST_WAIT = 30.0       # typed command -> the three DISPLAY TEST lines
SHOT_SETTLE = 1.0      # let the last DISPLAY TEST print land before the dump
FAULT_KEYS = ("Exc ", "PanicKernExec", "FAULT:", "KERN 4", "KERN-4",
              "HEAP CORRUPTED", "Panic ")

rows = []              # (ok, name, detail)


def row(name, ok, detail=""):
    rows.append((bool(ok), name, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f": {detail}" if detail else ""), flush=True)
    return ok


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


# --- minimal boot disk (the kernel mounts a FAT32 partition at boot) ---------
def stage_disk():
    print(f"== building {DISK} ({DISK_MB} MB, empty FAT32 partition at LBA "
          f"{PART_LBA})", flush=True)
    for p in (DISK, FSIMG):
        if p.exists():
            p.unlink()
    with open(DISK, "wb") as f:
        f.truncate(DISK_MB * 1024 * 1024)
    with open(FSIMG, "wb") as f:
        f.truncate(PART_SECTORS * 512)
    sh("mkfs.fat", "-F", "32", FSIMG, check=True,
       stdout=subprocess.DEVNULL)
    entry = (bytes([0x80, 0x00, 0x02, 0x00, 0x0C, 0x00, 0x02, 0x00])
             + PART_LBA.to_bytes(4, "little")
             + PART_SECTORS.to_bytes(4, "little"))
    mbr = bytearray(512)
    mbr[446:462] = entry
    mbr[510], mbr[511] = 0x55, 0xAA
    payload = FSIMG.read_bytes()
    with open(DISK, "r+b") as f:
        f.seek(OFFSET)
        f.write(payload)
        f.seek(0)
        f.write(mbr)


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
        s.settimeout(5)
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
        for _ in range(10):
            line = f.readline()
            if not line or b"return" in line or b"error" in line.lower():
                break
        f.close()
        s.close()
    except OSError as exc:
        print(f"  [WARN] QMP screendump failed: {exc}", flush=True)
        return False
    for _ in range(20):
        if png.exists() and png.stat().st_size > 1000:
            return True
        time.sleep(0.15)
    return png.exists() and png.stat().st_size > 1000


# --- the pixel assertion on the real scanout ---------------------------------
BLUE = (0, 0, 128)          # display_clear(0x00000080u) -> B,G,R = 80,00,00
GREEN = (0, 255, 0)         # border colour 0x0000FF00
WHITE = (255, 255, 255)     # banner foreground 0x00FFFFFF


def check_pixels(png):
    """Blue field, green border and white glyph pixels must all be on screen."""
    try:
        from PIL import Image
    except Exception as exc:
        return False, f"PIL unavailable: {exc}", {}
    try:
        im = Image.open(png).convert("RGB")
    except Exception as exc:
        return False, f"cannot open {png}: {exc}", {}
    w, h = im.size
    px = im.load()
    blue = green = white = 0
    total = 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            r, g, b = px[x, y]
            total += 1
            if r < 40 and g < 40 and b > 90:
                blue += 1
            elif r < 60 and g > 180 and b < 60:
                green += 1
            elif r > 200 and g > 200 and b > 200:
                white += 1
    stats = {
        "size": f"{w}x{h}",
        "blue": round(100.0 * blue / max(total, 1), 1),
        "green": green,
        "white": white,
        "total": total,
    }
    ok = (stats["blue"] > 50.0      # the clear really covers the screen
          and green > 2000          # a full 4 px frame is ~16k samples / 4
          and white > 20)           # some banner glyph pixels survive
    detail = (f"{w}x{h}: blue {stats['blue']}% of {total} sampled px, "
              f"green {green}, white {white}")
    return ok, detail, stats


# --- boot, type `display test`, shoot ---------------------------------------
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
        time.sleep(0.15)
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
    """Boot, drive the VBE switch + `display test`, screendump.  Lock held."""
    for p in (LOG, SOCK, PNG):
        if p.exists():
            p.unlink()
    shot = False
    print(f"== booting {KERNEL} with -vga std + QMP {SOCK.name}", flush=True)
    with open(LOG, "wb") as lf:
        vm = subprocess.Popen(qemu_argv(), stdin=subprocess.PIPE, stdout=lf,
                              stderr=subprocess.STDOUT, env=clean_env())
        try:
            pos = wait_for(LOG, PROMPTS, 0, PROMPT_WAIT)
            for typed, markers in STEPS:
                print(f"  [INFO] prompt seen; typing {typed!r}", flush=True)
                vm.stdin.write(typed.encode() + b"\n")
                vm.stdin.flush()
                try:
                    for marker in markers:
                        pos = wait_for(LOG, marker, pos, TEST_WAIT)
                except (RuntimeError, OSError) as exc:
                    # A missing marker is itself evidence; still take the shot.
                    print(f"  [WARN] {exc}", flush=True)
            time.sleep(SHOT_SETTLE)
            shot = qmp_screendump(PNG)
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
    text = LOG.read_text(errors="replace") if LOG.exists() else ""
    return text, shot


def main():
    global KERNEL, LOG, PNG
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kernel", default=str(KERNEL))
    ap.add_argument("--log", default=str(LOG))
    ap.add_argument("--png", default=str(PNG))
    args = ap.parse_args()
    KERNEL, LOG, PNG = Path(args.kernel), Path(args.log), Path(args.png)

    print("== r1_display_test_visual: kernel VBE framebuffer, visual proof")
    print(f"   kernel: {KERNEL}")
    print("   NOTE: the kernel's own DISPLAY SELF-TEST. Not the S60 UI, not "
          "WSERV, not an E32 app.")
    if not KERNEL.exists():
        print(f"\nRESULT: FAIL (kernel missing: {KERNEL})")
        return 1
    for tool in ("qemu-system-i386", "mkfs.fat"):
        if not shutil.which(tool):
            print(f"\nRESULT: FAIL (required tool missing: {tool})")
            return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)
    lock = take_lock()
    try:
        stage_disk()
        text, shot = boot_type_and_shoot()
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()

    print("\n== serial DISPLAY TEST lines")
    display_lines = [ln.strip() for ln in text.splitlines()
                     if "DISPLAY TEST" in ln]
    for ln in display_lines:
        print("   ", ln)
    if not display_lines:
        print("    (none)")

    print("\n== results")
    row("serial: DISPLAY TEST lines captured", bool(display_lines),
        f"{len(display_lines)} lines")
    for marker in MARKERS:
        row(f"serial: {marker.decode()}", marker.decode() in text)
    row("serial: pixel readback OK (not MISMATCH)",
        "DISPLAY TEST: pixel readback" in text
        and "readback bg=" in text and " OK" in text
        and "MISMATCH" not in text,
        next((ln for ln in display_lines if "readback" in ln), ""))
    faults = [ln for ln in text.splitlines()
              if any(k in ln for k in FAULT_KEYS)]
    row("no exception/panic in log", not faults,
        faults[0][:120] if faults else "")
    px_ok, px_detail, _ = check_pixels(PNG)
    row("screendump: blue field + green border + white glyphs", px_ok,
        px_detail)
    row("screendump PNG on disk", bool(shot and PNG.exists()),
        f"{PNG} ({PNG.stat().st_size} bytes)" if PNG.exists() else str(PNG))

    print(f"\nserial log: {LOG}")
    print(f"PNG       : {PNG}")
    ok = all(ok for ok, _, _ in rows)
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
