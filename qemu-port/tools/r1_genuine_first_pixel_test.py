#!/usr/bin/env python3
"""r1_genuine_first_pixel_test.py -- first visible-window pixel harness.

PREPARED, NOT EXECUTED.  This harness exists to prove a *visible* S60-style
window the moment the kernel U/S fix lands.  It has never been run: no QEMU
boot has been performed against it, and it makes no claim that any window,
desktop or pixel exists today.  Until it is run, IPC/log markers stay the
authoritative evidence of window creation (see
docs/EWSRV_CLIENT_BLOCKER.md), exactly as docs/SCREENDUMP_VERIFICATION.md::
"Status" says.

What it will do when run for real:

1. Stage the whole documented set the S60 launch harness stages -- boot list,
   core DLLs, every s60stage/manifest.json image, resources/ and graphics/
   data, plus the provider closure -- and add exactly one extra file:
   genuine/guifixture/GUIFIXTURE.E32 as the BARE FAT name ``GUIFIXTURE.E32``
   at the volume root.  The fixture is deliberately NOT added to any manifest
   (s60stage, resources, graphics, BUILD_MANIFEST, kGenuineBootList): it is
   typed by hand at the prompt, so no boot list and no manifest entry has to
   change for the proof to work.  The harness re-checks that fact each run.
2. Boot the port kernel headless with ``-vga std`` and a QMP socket, wait for
   the genuine ESHELL prompt ``C:/>``, and type ``GUIFIXTURE.E32`` at it --
   the same kernel-shell ``Exec`` syntax tools/r1_genuine_s60_launch_test.py
   feeds for the S60 chain.
3. Wait for the fixture's own ``GUIFIXTURE:`` serial markers, settle, then
   take a PNG screendump over QMP (``{"execute":"screendump", ... "format":
   "png"}`` -- the sequence in tools/r1_genuine_retire_test.py:354-379) and
   assert a deterministic pixel set from the fixture's draw.

Deterministic assertion (genuine/guifixture/guifixture_app.cpp, DrawPatch):
the fixture fills the whole screen device with four quadrants -- top left red
(0xff,0,0), top right green (0,0xff,0), bottom left blue (0,0,255), bottom
right white (0xff,0xff,0xff) -- black outline, white base.  The harness probes
each quadrant centre at the 640x400 screen the fixture draws at, scales to the
captured image, and searches small std-VGA pan offsets instead of using fixed
LFB coordinates (docs/SCREENDUMP_VERIFICATION.md "Caveats": +16x/+72y and
+72y measured; tools/r1_gcblit_test.py:262-290 is the precedent, including its
+-tolerance-per-channel rule).  All four probes must match AND be pairwise
distinct, so neither a blank screen nor a single flat colour can pass.

--dry-run prints the staged set, the typed command(s), the screendump path and
the feeder timeline and boots nothing -- it creates no disk image, takes no
lock and starts no QEMU.  A real run takes flock(qemu-port/.sybian/
qemu-slot.lock) so it never races another QEMU harness, and runs with
LD_LIBRARY_PATH and R1_FS_CHANNEL removed from the environment.

Usage (from qemu-port/):
  python3 tools/r1_genuine_first_pixel_test.py --dry-run   # print the plan
  python3 tools/r1_genuine_first_pixel_test.py             # boot + assert
Exit 0 = the patch was seen on screen; 1 = at least one FAIL.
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

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
KERNEL = PORT / "build" / "kernfull.elf"
GEN = PORT / "genuine" / "build"
GUIFIXTURE = PORT / "genuine" / "guifixture" / "GUIFIXTURE.E32"
LOCK = PORT / ".sybian" / "qemu-slot.lock"
S60_MANIFEST = PORT / "s60stage" / "manifest.json"
RESOURCE_MANIFEST = PORT / "resources" / "manifest.json"
GRAPHICS_MANIFEST = PORT / "graphics" / "manifest.json"
BUILD_MANIFEST = PORT / "genuine" / "BUILD_MANIFEST.json"
BOOTLIST = PORT / "variant" / "e32load.cpp"

# The existing manifest staging pass (boot list, core DLLs, manifest images,
# resource/graphics data, provider closure) is owned by the S60 launch
# harness; reuse it so this harness can never drift from it.
sys.path.insert(0, str(HERE))
import r1_genuine_s60_launch_test as s60  # noqa: E402

OUTDIR = Path("/tmp/opencode")
DISK = OUTDIR / "genuine_first_pixel.img"
FSIMG = OUTDIR / "genuine_first_pixel_fs.img"
LOG = OUTDIR / "genuine_first_pixel.log"
PNG = OUTDIR / "genuine_first_pixel.png"
SOCK = OUTDIR / "genuine_first_pixel.qmp.sock"

DISK_MB = 128
PART_START_LBA = 2048
# Genuine Symbian FAT32 requires >65525 clusters (BPB_TotSec16==0); an 8 MiB
# volume is classified FAT16 and rejected by CFatMountCB::MountL, leaving C:
# unmounted so genuine WSERV cannot find \SYSTEM\DATA\WSINI.INI.  Match the
# passing r1_genuine_gui_boot_test.py geometry: 96 MiB / ~193k clusters.
PART_SECTORS = 196608
FS_SIZE = PART_SECTORS * 512
OFFSET_BYTES = PART_START_LBA * 512

# Bare FAT name at the volume root: no directory, no manifest entry.  This is
# what gets typed at the prompt, exactly like the `guishell` style typing in
# tools/r1_genuine_qemu_smoke-adjacent harnesses.
FAT_NAME = "GUIFIXTURE.E32"
TYPE_COMMAND = FAT_NAME

PROMPT = b"C:/>"
FIXTURE_MARKERS = (b"GUIFIXTURE: window drawn", b"GUIFIXTURE: appui constructed")

PROMPT_WAIT = 150.0     # boot chain -> ESHELL prompt (VBE boot is slower)
FIXTURE_WAIT = 60.0     # typed command -> fixture markers
SHOT_SETTLE = 2.0       # let the window settle after the draw marker

# The fixture draws into CWsScreenDevice at its own pixel size; 640x400 is the
# size the port's std-VGA screen device reports (r1_gcblit_test.py's gradient
# test uses the same geometry and scales to a 1024x768 LFB).  QEMU does not pin
# the screendump geometry: -vga std in text mode yields a 720x400 std-VGA
# buffer (that is what the first real run produced), so check_patch() treats
# the actual dump size as a first-class basis as well as the 640x400 draw size
# and the 1024x768 LFB.
SCREEN = (640, 400)
LFB = (1024, 768)
TOL = 16                # per channel; the patch colours are 0x00/0xff

# (label, expected RGB, LFB probe point) -- quadrant centres in the fixture's
# 640x400 draw space, clear of the black outline and of the fixture's text
# rows (y 20-60).
PATCH_PROBES = (
    ("top left red", (0xFF, 0x00, 0x00), (160, 100)),
    ("top right green", (0x00, 0xFF, 0x00), (480, 100)),
    ("bottom left blue", (0x00, 0x00, 0xFF), (160, 300)),
    ("bottom right white", (0xFF, 0xFF, 0xFF), (480, 300)),
)

FAULT_KEYS = ("Exc ", "PanicKernExec", "FAULT:", "KERN 4", "KERN-4",
              "HEAP CORRUPTED", "Panic ")

rows = []   # (ok, name, detail)


def row(name, ok, detail=""):
    rows.append((bool(ok), name, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f": {detail}" if detail else ""))
    return ok


def sh(*args, **kw):
    print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    return subprocess.run([str(a) for a in args], **kw)


def clean_env():
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "R1_FS_CHANNEL"):
        env.pop(k, None)
    return env


# --- staged set --------------------------------------------------------------
def fixture_facts():
    """(bytes, [(provider, slots)], total slots) straight from the image."""
    blob = GUIFIXTURE.read_bytes()
    blocks = s60.import_blocks(GUIFIXTURE)
    return len(blob), blocks, sum(count for _, count in blocks)


def staged_set():
    """s60 manifest/boot/data staging + GUIFIXTURE.E32 as a bare FAT name."""
    staged = list(s60.build_staged())
    staged.append(("GUIFIXTURE (typed at the prompt, in no manifest)",
                   GUIFIXTURE, FAT_NAME))
    return staged


def not_in_any_manifest():
    """Read-only proof that the fixture needs no manifest/boot-list change."""
    out = []
    for label, path in (("s60stage/manifest.json", S60_MANIFEST),
                        ("resources/manifest.json", RESOURCE_MANIFEST),
                        ("graphics/manifest.json", GRAPHICS_MANIFEST),
                        ("genuine/BUILD_MANIFEST.json", BUILD_MANIFEST),
                        ("variant/e32load.cpp kGenuineBootList", BOOTLIST)):
        try:
            hit = "GUIFIXTURE" in path.read_text(encoding="utf-8",
                                                 errors="ignore").upper()
        except OSError:
            hit = False
            label += " (unreadable)"
        out.append((not hit, label, "referenced" if hit else "clean"))
    return out


def stage_disk(staged):
    ok = True
    for label, src, name in staged:
        if not Path(src).exists():
            row(f"{label} source image present", False, f"missing {src}")
            ok = False
    if not row("kernel image present", KERNEL.exists(), str(KERNEL)):
        return False

    print(f"== building {DISK} ({DISK_MB} MB, {FS_SIZE >> 10} KiB FAT32 volume)")
    for p in (DISK, FSIMG):
        if p.exists():
            p.unlink()
    with open(DISK, "wb") as f:
        f.truncate(DISK_MB * 1024 * 1024)
    with open(FSIMG, "wb") as f:
        f.truncate(FS_SIZE)
    sh("mkfs.fat", "-F", "32", FSIMG, check=True)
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
    return ok and not missing


# --- QMP screendump (tools/r1_genuine_retire_test.py:354-379 pattern) --------
def qmp_screendump(sock_path, png):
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


# --- the deterministic pixel assertion --------------------------------------
def check_patch(png):
    """All four quadrant colours at the fixture's own draw positions.

    PATCH_PROBES are LFB coordinates in the fixture's 640x400 draw space.
    QEMU does not pin the dump geometry: -vga std in text mode yields a 720x400
    std-VGA buffer, while a graphics-mode dump is 640x400 or a full 1024x768
    LFB.  So probe coords are mapped into the *actual* image for each candidate
    basis -- the image size itself, the 640x400 draw size and the 1024x768 LFB
    -- and small std-VGA pan offsets are scanned (dx 0..16, dy 0..109), the
    r1_gcblit_test.py:262-290 rule.  Any basis/pan match must reproduce all
    four quadrant colours within TOL AND pairwise distinct, so a blank screen
    or a single flat colour can never pass.
    """
    try:
        from PIL import Image
    except Exception as exc:
        return False, f"PIL unavailable: {exc}", []
    try:
        im = Image.open(png).convert("RGB")
    except Exception as exc:
        return False, f"cannot open {png}: {exc}", []
    w, h = im.size
    if w < SCREEN[0] or h < SCREEN[1]:
        return False, f"image={w}x{h} (too small)", []
    # Candidate coordinate bases.  The actual dump size is tried first so a
    # screen-sized capture (720x400 std VGA or 640x400 graphics) matches
    # natively; the fixture draw size (640x400) and the full LFB (1024x768)
    # cover scaled captures of the same draw.
    bases = (
        (w, h, f"image {w}x{h}"),
        (SCREEN[0], SCREEN[1], "screen 640x400"),
        (LFB[0], LFB[1], "LFB 1024x768"),
    )
    for bw, bh, name in bases:
        for dy in range(0, 110):
            for dx in range(0, 17):
                probes, matched = [], True
                for label, want, (lx, ly) in PATCH_PROBES:
                    x = int((lx - dx) * w / bw)
                    y = int((ly - dy) * h / bh)
                    if not (0 <= x < w and 0 <= y < h):
                        matched = False
                        break
                    got = im.getpixel((x, y))
                    if any(abs(a - b) > TOL for a, b in zip(got, want)):
                        matched = False
                        break
                    probes.append((label, (x, y), got, want))
                if not matched:
                    continue
                if len({got for _, _, got, _ in probes}) != len(PATCH_PROBES):
                    return False, (f"quadrant colours not pairwise distinct at "
                                   f"{name}, pan -{dx}x,-{dy}y: "
                                   + ", ".join(f"{lbl}={got}"
                                               for lbl, _, got, _ in probes)), probes
                detail = (f"4/4 quadrants match, {name} basis, "
                          f"pan -{dx}x,-{dy}y (image={w}x{h}): "
                          + ", ".join(f"{lbl}@px({pt[0]},{pt[1]})={got}"
                                      for lbl, pt, got, _ in probes))
                return True, detail, probes
    return False, (f"quadrant patch not found in {w}x{h} image "
                   f"(image/screen/LFB bases, pan offsets 0..109/0..16)"), []


# --- boot, type the bare FAT name, shoot ------------------------------------
def wait_for(path, needle, pos, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            data = path.read_bytes()[pos:]
        except OSError:
            data = b""
        i = data.find(needle)
        if i >= 0:
            return pos + i + len(needle)
        time.sleep(0.15)
    raise RuntimeError(f"serial log missing {needle!r} (see {path})")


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


def boot_and_shoot(command):
    """Boot, type `command` at C:/>, settle, screendump.  Returns (text, shot).
    Caller holds the qemu-slot lock."""
    for p in (LOG, SOCK, PNG):
        if p.exists():
            p.unlink()
    shot = False
    argv = qemu_argv()
    print(f"== booting {KERNEL} with -vga std + QMP {SOCK.name}", flush=True)
    with open(LOG, "wb") as lf:
        vm = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=lf,
                              stderr=subprocess.STDOUT, env=clean_env())
        try:
            try:
                pos = wait_for(LOG, PROMPT, 0, PROMPT_WAIT)
                print(f"  [INFO] prompt seen; typing {command!r}", flush=True)
                vm.stdin.write(command.encode() + b"\n")
                vm.stdin.flush()
            except (RuntimeError, OSError) as exc:
                pos = None
                print(f"  [WARN] {exc} -- not typed, dumping the screen anyway",
                      flush=True)
            if pos is not None:
                # Best effort: a missing marker is evidence too, so the
                # screendump below still happens and the assertion still runs.
                for marker in FIXTURE_MARKERS:
                    try:
                        pos = wait_for(LOG, marker, pos, FIXTURE_WAIT)
                    except RuntimeError as exc:
                        print(f"  [WARN] {exc}", flush=True)
                        break
            time.sleep(SHOT_SETTLE)
            shot = qmp_screendump(SOCK, PNG)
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
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="print the staged set, commands and screendump path; "
                         "boot nothing")
    ap.add_argument("--tag", default="", help="suffix for the output files")
    args = ap.parse_args()

    global DISK, FSIMG, LOG, PNG, SOCK
    if args.tag:
        DISK = OUTDIR / f"genuine_first_pixel_{args.tag}.img"
        FSIMG = OUTDIR / f"genuine_first_pixel_{args.tag}_fs.img"
        LOG = OUTDIR / f"genuine_first_pixel_{args.tag}.log"
        PNG = OUTDIR / f"genuine_first_pixel_{args.tag}.png"
        SOCK = OUTDIR / f"genuine_first_pixel_{args.tag}.qmp.sock"

    print("== r1_genuine_first_pixel_test: first visible window, pixel proof")
    print("   PREPARED HARNESS -- no QEMU run by this invocation unless "
          "real mode is chosen, and no UI is claimed to exist today.")
    print(f"kernel  : {KERNEL}")
    print(f"fixture : {GUIFIXTURE}")

    if not GUIFIXTURE.exists():
        print("\nRESULT: FAIL (fixture image missing)")
        return 1
    size, blocks, slots = fixture_facts()
    print(f"          {size} bytes, {len(blocks)} providers, {slots} IAT slots ("
          + ", ".join(f"{k}:{n}" for k, n in blocks) + ")")

    staged = staged_set()
    typed = [FAT_NAME]

    if args.dry_run:
        print(f"\n-- staged set ({len(staged)} files, manifest staging + 1)")
        for label, src, name in staged:
            mark = "" if Path(src).exists() else "  [MISSING]"
            print(f"   {label:46s} -> \\{name}{mark}")
        print("\n-- typed at the ESHELL prompt")
        for i, name in enumerate(typed, 1):
            print(f"   {i}. type {name!r} at {PROMPT.decode().strip()!r} "
                  f"(bare FAT name, no manifest entry)")
        print("\n-- fixture-not-staged guard (read-only)")
        for ok, label, detail in not_in_any_manifest():
            print(f"   [{'PASS' if ok else 'FAIL'}] {label}: {detail}")
        print("\n-- screendump")
        print(f"   QMP: unix:{SOCK}")
        print(f"   -> {PNG} (PNG, written {SHOT_SETTLE}s after the draw marker)")
        print("\n-- pixel assertion that a real run performs")
        for label, want, (lx, ly) in PATCH_PROBES:
            print(f"   {label:20s} want {want} at LFB ({lx},{ly}), "
                  f"+-{TOL}/channel, pan search dx 0..16 dy 0..109")
        print("\ntimeline: boot; wait for prompt (<=%ss); type %s; wait for %s "
              "(<=%ss); settle %ss; QMP screendump; assert"
              % (PROMPT_WAIT, FAT_NAME,
                 " / ".join(m.decode() for m in FIXTURE_MARKERS),
                 FIXTURE_WAIT, SHOT_SETTLE))
        print(f"real mode: flock({LOCK.relative_to(PORT)}) + clean_env "
              "(LD_LIBRARY_PATH, R1_FS_CHANNEL removed)")
        print("\nRESULT: DRY-RUN (no QEMU launched, nothing booted, no UI "
              "claimed)")
        return 0

    for tool in ("qemu-system-i386", "mkfs.fat", "mmd", "mcopy", "mdir"):
        if not shutil.which(tool):
            print(f"\nRESULT: FAIL (required tool missing: {tool})")
            return 1
    try:
        import PIL  # noqa: F401
    except Exception as exc:
        print(f"\nRESULT: FAIL (Pillow required for the pixel assertion: {exc})")
        return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)

    print("\n== fixture-not-staged guard (read-only)")
    for ok, label, detail in not_in_any_manifest():
        row(label, ok, detail)

    if not stage_disk(staged):
        print("\nRESULT: FAIL (staging)")
        return 1
    row("GUIFIXTURE.E32 is a bare FAT name at the volume root (no directory)",
        True, f"::{FAT_NAME}")

    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)   # serialise every QEMU run
        try:
            text, shot = boot_and_shoot(TYPE_COMMAND)
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    if not text.strip():
        print("\nRESULT: FAIL (empty serial log)")
        return 1

    print("\n== boot / launch anchors")
    row("genuine ESHELL banner", "ESHELL" in text, "")
    row("serial prompt reached", PROMPT.decode() in text, "")
    row("fixture process launched",
        any(ln for ln in text.splitlines()
            if "GUIFIXTURE" in ln and "started (user process" in ln), "")
    row("bare FAT name resolved (no 'not found' refusal)",
        f"{FAT_NAME}: not found" not in text,
        "FatReadPath miss" if f"{FAT_NAME}: not found" in text else "")
    for marker in FIXTURE_MARKERS:
        row(f"fixture marker {marker.decode()!r}",
            marker.decode() in text, "")
    faults = [ln.strip() for ln in text.splitlines()
              if any(k in ln for k in FAULT_KEYS)]
    row("no guest exception / panic / FAULT", not faults,
        "clean" if not faults else f"{len(faults)} line(s): {faults[:3]}")
    row("no AppArc command line refusal",
        "no AppArc command line" not in text,
        "fixture could not reach the AppArc launch path" if
        "no AppArc command line" in text else "")

    print("\n== visible-pixel assertion")
    row("QMP screendump produced", shot, str(PNG))
    if shot:
        ok, detail, _ = check_patch(PNG)
        row("GUIFIXTURE is visibly on screen", ok, detail)
    else:
        row("GUIFIXTURE is visibly on screen", False,
            "no screendump to assert")

    print(f"\nserial log: {LOG}")
    if PNG.exists():
        print(f"screendump: {PNG}")
    failed = [r for r in rows if not r[0]]
    print(f"\n{len(rows) - len(failed)} PASS, {len(failed)} FAIL")
    if failed:
        print("\nRESULT: FAIL")
        return 1
    print("\nRESULT: PASS (the fixture's deterministic patch was seen on screen)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
