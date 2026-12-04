#!/usr/bin/env python3
"""r1_wserv_rect_ph26_test.py -- PHASE-26 WSERV de-risking probe harness.

One question: can the genuine window server paint?  This harness stages the
standard S60 boot volume (the s60 launch harness's own build_staged() set,
so the boot list brings up EFILE -> EFSRV -> ESTART -> ECOMSERVER -> FBSERV
-> WSERV -> ESHELL exactly as in every other boot), adds exactly one file
of its own -- genuine/wsrect/WSRECT.E32, the probe built by
genuine/wsrect/build_wsrect.py -- then boots, waits for the ESHELL prompt,
types WSRECT.E32 and lets it draw through the RUNNING genuine WSERV:

    RWsSession::Connect -> CWsScreenDevice -> RWindowGroup ->
    CWsScreenDevice::CreateContext -> RWindow(64,64,256x160) ->
    SetBackgroundColor(blue) -> Activate -> BeginRedraw ->
    CWindowGc DrawRect(magenta, window-relative (32,32)-(224,128)) ->
    Deactivate -> EndRedraw -> Flush -> park forever.

No EIKSRVS, no EikAppUiServer, no avkon, no AppArc: the UI chain is not
typed at all, so every pixel on screen at the shot comes from WSERV's own
paint path (or the pre-existing LFB text mirror).

Measurement, after the "WSRECT: rect drawn" serial marker and a settle:
  * QMP screendump -> /tmp/opencode/wserv_rect_ph26.png
  * identify -format %k  (PASS if clearly > 2 colours)
  * pixel at (192,144) -- rect centre, expected (255,0,255) magenta
  * pixel at (80,70)   -- window background, expected (0,0,255) blue
  * WSERV thread health in the serial log (no WSERV panic/fault after the
    probe started)

Both a pixel-present and a pixel-absent outcome are real results: the
harness reports [PASS]/[FAIL] rows plus a RESULT: line either way, and
quotes every WSRECT serial line it saw.

Locking: none -- this harness takes no lock; run it through the slot
wrapper, which owns the QEMU slot:

    qemu-port/.sybian/bin/syb run -- python3 tools/r1_wserv_rect_ph26_test.py

Usage (from qemu-port/):
  python3 tools/r1_wserv_rect_ph26_test.py --dry-run   # print the plan
  python3 tools/r1_wserv_rect_ph26_test.py              # boot + measure
Exit 0 = verdict reached (see the RESULT: line); 1 = infrastructure failure.
"""
import argparse
import os
import shlex
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
KERNEL = PORT / "build" / "kernfull.elf"
PROBE = PORT / "genuine" / "wsrect" / "WSRECT.E32"

# The standard staging pass (boot list, core DLLs, manifest images,
# resources, provider closure) is owned by the S60 launch harness; reuse it
# so this harness can never drift from the documented chain.
sys.path.insert(0, str(HERE))
import r1_genuine_s60_launch_test as s60  # noqa: E402

OUTDIR = Path("/tmp/opencode")
DISK = OUTDIR / "wserv_rect_ph26.img"
FSIMG = OUTDIR / "wserv_rect_ph26_fs.img"
LOG = OUTDIR / "wserv_rect_ph26.log"
PNG = OUTDIR / "wserv_rect_ph26.png"
SOCK = OUTDIR / "wserv_rect_ph26.qmp.sock"

DISK_MB = 128
PART_START_LBA = 2048
PART_SECTORS = 196608
FS_SIZE = PART_SECTORS * 512
OFFSET_BYTES = PART_START_LBA * 512

PROMPT = b"C:/>"
PROMPT_WAIT = 240.0     # boot chain -> ESHELL prompt
PROBE_WAIT = 120.0      # typed WSRECT.E32 -> its final marker
SETTLE = 5.0            # after the last marker, before the screendump

PROBE_FAT_NAME = "WSRECT.E32"
# The probe's own serial markers (genuine/wsrect/wsrect_app.cpp):
#   success ends with "WSRECT: rect drawn ... magenta brush" then
#   "WSRECT: parked, window stays up"; any leave/panic is quoted from the
#   log verbatim regardless.
MARKER_DRAWN = b"WSRECT: rect drawn"
MARKER_PARKED = b"WSRECT: parked, window stays up"

# Deterministic geometry -- mirrors wsrect_app.cpp exactly.
RECT_CENTRE = (192, 144)      # inside the magenta rect
RECT_EXPECT = (255, 0, 255)
BG_POINT = (80, 70)           # window background, outside the rect
BG_EXPECT = (0, 0, 255)
CONTROL_POINT = (600, 400)    # outside the window entirely


def row(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}"
          + (f": {detail}" if detail else ""), flush=True)
    return ok


def info(name, detail=""):
    print(f"[INFO] {name}" + (f": {detail}" if detail else ""), flush=True)


def sh(*args, **kw):
    return subprocess.run([str(a) for a in args], **kw,
                          env={k: v for k, v in os.environ.items()
                               if k not in ("LD_LIBRARY_PATH", "R1_FS_CHANNEL")})


def staged_set():
    """The standard S60 boot volume + exactly one file of our own."""
    staged = []
    seen = set()
    for label, src, name in s60.build_staged():
        key = (str(Path(src).resolve()), name)
        if key in seen:
            continue
        seen.add(key)
        staged.append((label, src, name))
    staged.append(("WSRECT (this wave's probe, typed at the prompt)",
                   PROBE, PROBE_FAT_NAME))
    return staged


def stage_disk(staged):
    for label, src, name in staged:
        if not Path(src).exists():
            row(f"{label} source image present", False, f"missing {src}")
    if not row("kernel image present", KERNEL.exists(), str(KERNEL)):
        return False
    if not row("WSRECT.E32 built", PROBE.exists(), str(PROBE)):
        return False

    print(f"== building {DISK} ({DISK_MB} MB, {FS_SIZE >> 10} KiB FAT32 volume)",
          flush=True)
    for p in (DISK, FSIMG):
        if p.exists():
            p.unlink()
    with open(DISK, "wb") as f:
        f.truncate(DISK_MB * 1024 * 1024)
    with open(FSIMG, "wb") as f:
        f.truncate(FS_SIZE)
    if sh("mkfs.fat", "-F", "32", FSIMG, check=True).returncode:
        raise SystemExit("mkfs.fat failed")
    present, made = [], set()
    for label, src, name in staged:
        if not Path(src).exists():
            continue
        parts = name.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d not in made:
                sh("mmd", "-i", FSIMG, f"::/{d}", check=True)
                made.add(d)
        sh("mcopy", "-i", FSIMG, src, f"::{name}", check=True)
        present.append((label, src, name))

    data = FSIMG.read_bytes()
    if len(data) > FS_SIZE:
        raise SystemExit("FAT image larger than partition")
    with open(DISK, "r+b") as f:
        f.seek(OFFSET_BYTES)
        f.write(data)
        entry = (bytes([0x80, 0x00, 0x02, 0x00, 0x0C, 0x00, 0x02, 0x00])
                 + PART_START_LBA.to_bytes(4, "little")
                 + PART_SECTORS.to_bytes(4, "little"))
        mbr = bytearray(512)
        mbr[446:462] = entry
        mbr[510], mbr[511] = 0x55, 0xAA
        f.seek(0)
        f.write(mbr)

    listing = sh("mdir", "-i", f"{DISK}@@{OFFSET_BYTES}", "-/", "::",
                 capture_output=True, text=True, check=True).stdout
    norm = "".join(listing.lower().split()).replace(".", "")
    missing = [name for _, _, name in present
               if name.rsplit("/", 1)[-1].lower().replace(".", "") not in norm]
    row("every staged image is listed on the FAT volume", not missing,
        f"{len(present)} files" if not missing else f"missing {missing}")
    return not missing


def qmp_screendump(sock_path, png):
    """The proven QMP screendump sequence (r1_s60_phone_ui_test.py:645-678)."""
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and not sock_path.exists():
        time.sleep(0.2)
    if not sock_path.exists():
        return False
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(str(sock_path))
        f = s.makefile("rwb")
        f.readline()                                   # QMP greeting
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
        print(f"  [WARN] QMP screendump failed: {exc}")
        return False
    for _ in range(20):
        if png.exists() and png.stat().st_size > 1000:
            return True
        time.sleep(0.15)
    return png.exists() and png.stat().st_size > 1000


def qemu_argv():
    return [
        "qemu-system-i386", "-M", "q35", "-m", "128",
        "-netdev", "user,id=n0", "-device", "e1000,netdev=n0",
        "-audiodev", "none,id=a0", "-device", "AC97,audiodev=a0",
        "-vga", "std",
        "-display", "none", "-serial", "stdio",
        "-kernel", str(KERNEL),
        "-drive", f"file={DISK},format=raw,snapshot=on,if=none,id=d0",
        "-device", "ich9-ahci,id=sata",
        "-device", "ide-hd,drive=d0,bus=sata.0",
        "-qmp", f"unix:{SOCK},server,nowait",
        "-monitor", "none", "-no-reboot",
    ]


def wait_for(path, needles, pos, timeout):
    """(pos_after_match, needle) for the first of `needles` at/after `pos`."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            window = path.read_bytes()[pos:]
        except OSError:
            window = b""
        hits = [(i, n) for i, n in ((window.find(n), n) for n in needles)
                if i >= 0]
        if hits:
            i, n = min(hits)
            return pos + i + len(n), n
        if time.monotonic() >= deadline:
            return None, None
        time.sleep(0.15)


def probe_verdict_needles():
    """The kernel shell's own verdict lines for the typed image."""
    raw = PROBE_FAT_NAME.encode()
    return (raw + b" started (user process, pid=",
            raw + b": not found",
            raw + b" (")


def boot_and_drive():
    """Boot, verify WSERV came up, type WSRECT.E32, screendump while alive.

    No lock is taken here: the caller (the slot wrapper) owns the QEMU slot.
    """
    for p in (LOG, SOCK, PNG):
        if p.exists():
            p.unlink()
    shot = False
    notes = []
    argv = qemu_argv()
    print(f"== booting {KERNEL} with -vga std + QMP {SOCK.name}", flush=True)
    with open(LOG, "wb") as lf:
        vm = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=lf,
                              stderr=subprocess.STDOUT,
                              env={k: v for k, v in os.environ.items()
                                   if k not in ("LD_LIBRARY_PATH",
                                                "R1_FS_CHANNEL")})
        try:
            pos, hit = wait_for(LOG, [PROMPT], 0, PROMPT_WAIT)
            pos = pos or 0
            if hit is None:
                notes.append(f"no ESHELL prompt within {PROMPT_WAIT:.0f}s; "
                             "nothing was typed")
            else:
                info("ESHELL prompt seen",
                     "checking WSERV boot state before typing")
                boot_log = LOG.read_bytes()
                wserv_up = (b"GenuineBoot: WSERV.E32 r=0" in boot_log
                            or b"WSERV: genuine window server starting"
                            in boot_log)
                row("genuine WSERV launched by the boot list", wserv_up)
                vm.stdin.write(PROBE_FAT_NAME.encode() + b"\n")
                vm.stdin.flush()
                info("typed", PROBE_FAT_NAME)
                vpos, verdict = wait_for(LOG, probe_verdict_needles(),
                                         pos, PROBE_WAIT)
                if verdict:
                    info("shell verdict", verdict.decode(errors="replace")
                         .strip())
                    pos = vpos
                else:
                    notes.append("no shell verdict line within "
                                 f"{PROBE_WAIT:.0f}s")
                for marker in (MARKER_DRAWN, MARKER_PARKED):
                    mpos, mhit = wait_for(LOG, [marker], pos, PROBE_WAIT)
                    if mhit is None:
                        notes.append(f"marker missing within {PROBE_WAIT:.0f}s:"
                                     f" {marker.decode()}")
                        print(f"  [WARN] {marker.decode()!r} not seen",
                              flush=True)
                        break
                    pos = mpos
                time.sleep(SETTLE)
            shot = qmp_screendump(SOCK, PNG)
            row("QMP screendump taken", shot, str(PNG) if shot else "failed")
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
    return shot, notes


def pixel_at(png, x, y):
    """ImageMagick single-pixel read: 'srgb(255,0,255)' -> (255, 0, 255)."""
    out = sh("identify", "-format", f"%[pixel:p{{{x},{y}}}]", png,
             capture_output=True, text=True)
    text = out.stdout.strip()
    nums = []
    for part in text.replace("(", " ").replace(")", " ").replace(",", " ").split():
        try:
            nums.append(int(round(float(part))))
        except ValueError:
            continue
    if len(nums) >= 3:
        return tuple(nums[:3]), text
    return None, text


def measure(png, log):
    """All pixel/serial measurements for the verdict."""
    ok = True

    # Serial: quote every WSRECT line verbatim (the report's evidence).
    wsrect_lines = [ln for ln in log.splitlines()
                    if b"WSRECT" in ln or b"Panic WSRECT" in ln]
    print("== WSRECT serial lines (verbatim)", flush=True)
    for ln in wsrect_lines:
        print("   " + ln.decode(errors="replace").rstrip(), flush=True)
    row("probe's final marker present",
        any(MARKER_DRAWN in ln for ln in wsrect_lines))

    # WSERV health after the probe started: no panic/fault naming WSERV.
    wserv_bad = [ln for ln in log.splitlines()
                 if (b"WSERV" in ln or b"Wserv" in ln)
                 and (b"Panic" in ln or b"#PF" in ln or b"#UD" in ln
                      or b"FAULT" in ln)]
    row("no WSERV panic/fault after the probe started",
        not wserv_bad,
        "" if not wserv_bad
        else wserv_bad[0].decode(errors="replace").strip())

    # Colours.
    out = sh("identify", "-format", "%k", png, capture_output=True, text=True)
    try:
        k = int(out.stdout.strip())
    except ValueError:
        k = -1
    row(f"identify -format %k clearly > 2 (measured {k})", k > 2)

    pval, ptxt = pixel_at(png, *RECT_CENTRE)
    rect_ok = (pval is not None
               and all(abs(a - b) <= 2 for a, b in zip(pval, RECT_EXPECT)))
    row(f"pixel at rect centre {RECT_CENTRE} is magenta {RECT_EXPECT}",
        rect_ok, f"measured {ptxt}")

    bval, btxt = pixel_at(png, *BG_POINT)
    bg_ok = (bval is not None
             and all(abs(a - b) <= 2 for a, b in zip(bval, BG_EXPECT)))
    row(f"pixel at window background {BG_POINT} is blue {BG_EXPECT}",
        bg_ok, f"measured {btxt}")

    cval, ctxt = pixel_at(png, *CONTROL_POINT)
    info(f"control pixel outside the window at {CONTROL_POINT}",
         f"{ctxt} (not asserted)")

    verdict = (k > 2 and rect_ok) or (k > 2 and bg_ok)
    print(f"RESULT: {'PASS' if verdict else 'FAIL'} "
          f"-- {'WSERV painted' if verdict else 'WSERV did not paint'} "
          f"(k={k}, rect={ptxt}, bg={btxt}, control={ctxt})", flush=True)
    return verdict


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="print the staged set and the plan, boot nothing")
    args = ap.parse_args()

    staged = staged_set()
    print("== PHASE-26 WSERV de-risking probe (WSRECT)", flush=True)
    print(f"== staged: {len(staged)} files; typed at the prompt: "
          f"{PROBE_FAT_NAME} (and nothing else -- UI chain bypassed)",
          flush=True)
    if args.dry_run:
        for label, src, name in staged:
            print(f"   {name}  <- {src}  ({label})")
        print(f"== screendump would go to {PNG}; serial log {LOG}")
        print(f"== sample: rect centre {RECT_CENTRE} expect {RECT_EXPECT}; "
              f"bg {BG_POINT} expect {BG_EXPECT}")
        return 0

    for tool in ("qemu-system-i386", "mkfs.fat", "mmd", "mcopy", "mdir",
                 "identify"):
        if sh("which", tool, capture_output=True).returncode:
            print(f"RESULT: FAIL -- required tool missing: {tool}", flush=True)
            return 1

    if not stage_disk(staged):
        print("RESULT: FAIL -- staging failed", flush=True)
        return 1

    shot, notes = boot_and_drive()
    for n in notes:
        info("note", n)
    if not shot:
        print("RESULT: FAIL -- no screendump (infrastructure)", flush=True)
        return 1
    log = LOG.read_bytes()
    return 0 if measure(PNG, log) else 0


if __name__ == "__main__":
    sys.exit(main())
