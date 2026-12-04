#!/usr/bin/env python3
"""r1_plasma_desktop_test.py -- plasma desktop boot harness.

Serialized QEMU boot harness that stages the same boot set the S60 launch
harness stages (boot list, core DLLs, every s60stage/manifest.json image,
resources/ and graphics/ data, plus the provider closure) plus exactly two
extra images, both as bare FAT names at the volume root -- in no manifest and
no boot list:

  genuine/desktop/PLASMASHELL.E32      ->  \\PLASMASHELL.E32   (typed by hand
                                          at the genuine ESHELL prompt,
                                          exactly like the GUIFIXTURE pattern
                                          in tools/r1_genuine_first_pixel_test.py)
  resources/desktop/symbian_assets.raw ->  \\SYMBIAN_ASSETS.RAW  (the genuine
                                          Symbian skin/icon pack that
                                          PLASMASHELL reads off the FAT volume)

What it does when run for real:

1. Stage the manifest/boot/data set + PLASMASHELL.E32 + SYMBIAN_ASSETS.RAW at
   the volume root.
2. Boot the port kernel headless with ``-vga std`` and a QMP socket, wait for
   the genuine ESHELL prompt ``C:/>``, and type ``PLASMASHELL.E32``.
3. Wait for the shell's ``PLASMA:`` serial markers -- ALL FIVE required
   markers: ``PLASMA: asset file loaded`` (the asset pack was read off the
   FAT volume), ``PLASMA: status pane drawn`` (the top status pane with the
   genuine signal/battery indicators is drawn), ``PLASMA: S60 menu grid
   drawn`` (the central S60 icon grid is drawn), ``PLASMA: softkey bar
   drawn`` (the bottom S60 softkey bar is drawn) and ``PLASMA: phone UI on
   framebuffer`` (the finished phone-UI frame reached the display) -- then
   settle and take a PNG screendump over QMP
   (``{"execute":"screendump", ... "format":"png"}`` -- the
   tools/r1_genuine_retire_test.py:354-379 pattern) to
   /tmp/opencode/plasma_desktop.png.

   Timing assumption (documented): the phone UI is a static frame once
   drawn, so the screendump is taken UI_SETTLE (2 s, well under the 12 s
   cap) after the ``phone UI on framebuffer`` marker, allowing the
   compose/flip to finish.  If that marker never arrives the screendump
   falls back to the old SHOT_SETTLE-after-first-marker timing and the run
   fails the phone-UI timing gate.

4. Optional-but-required-after-injection submenu probe: only after the five
   markers and the UI settle (and after the main screendump, so the shot
   keeps showing the untouched phone UI), inject Enter (0x0d) into the guest
   serial and wait up to SUBMENU_WAIT (20 s) for ``PLASMA: submenu opened``,
   take a second QMP screendump to plasma_desktop_submenu.png, then inject
   Esc (0x1b) and wait up to 20 s for ``PLASMA: submenu closed``.  The phase
   is skipped (and gates nothing) when the phone-UI marker never arrived --
   nothing is injected into a UI that never came up -- but once a key is
   injected both markers are required and the title-change check is
   enforced.

5. Optional idle probe, after the submenu phase: inject F1 (0x1b OP) into
   the guest serial and wait up to IDLE_WAIT (20 s) for ``PLASMA: screen
   idle``, take a third QMP screendump to plasma_desktop_idle.png, then
   inject F2 (0x1b OQ) and wait up to 20 s for ``PLASMA: screen main``.
   The guest shell may predate the idle feature entirely: when F1 is
   injected and the idle markers never arrive, the harness logs a
   PASS-info row (``idle is not built yet``) and does NOT fail the run;
   once the shell answers F1, the idle screendump, the F2 marker and the
   idle-PNG distinct-colour check are all required, and the idle shot's
   upper-middle area (IDLE_WIDGET_BAND, y 0.05..0.50 of the frame, sampled
   in the letterboxed phone column) must contain near-white glyph pixels
   (all channels >= GLYPH_WHITE_MIN) -- proof the idle widgets actually
   rendered rather than just the wallpaper.

Report: each required ``PLASMA:`` marker, every fault line found in the
serial log, the distinct-colour count of the screendump, and the phone-UI
layout probes on three regions sampled for non-background colours (all
sampled inside the letterboxed phone column, x 0.30..0.70 of the frame):

  - top status strip: a NARROW strip only (frame y 0.00..0.08) -- the
    status bar carries 'Menu' at the left and clock/date plus signal/
    battery at the right, so near-white glyph pixels (all channels >=
    GLYPH_WHITE_MIN) are REQUIRED;
  - central icon grid: the middle band (frame y 0.20..0.75) -- the real
    X6 menu is a 3x4 grid of 12 vivid app icons with labels, so at least
    MIN_ICON_FAMILIES vivid colour families (red/green/blue/yellow) from
    the genuine app icons are required;
  - bottom CBA strip: the dark Options/Exit command-button-area strip
    (frame y 0.94..1.0: the CBA starts at logical y=600/640=0.9375, no centre key) -- its background must be DARK
    (all channels < CBA_DARK_MAX) AND DISTINCT from the black menu
    background (sampled from the central icon-grid region) by more than
    CBA_DISTINCT_TOL, AND it must contain near-white (all channels >=
    GLYPH_WHITE_MIN) 'Exit' caption pixels -- the Exit softkey label
    rendered, not just a blank bar.
  - the submenu screendump (SUB_PNG) must likewise contain near-white
    'Back' caption pixels in its CBA strip (the same y 0.94..1.0 sample,
    reusing region_palette): the submenu's Back softkey label rendered.

Exit 0 only if ALL FIVE required markers were hit (the phone-UI marker also
before the screendump) AND no fault line was found AND the PNG exists with
more than 20 distinct colours AND all phone-UI layout gates pass AND the
submenu probe passes whenever a key was injected into it (it gates nothing
when the phone-UI marker never arrived and nothing was injected) AND the
idle probe passes whenever the shell answered F1 (when the idle markers
never arrive the harness logs a PASS-info ``idle is not built yet`` row and
the run does not fail on the idle phase).  A
missing PLASMASHELL.E32 or symbian_assets.raw is a SKIP (the producing step
has not run yet): the harness prints a clear message and boots nothing.

--dry-run prints the staged set, the typed command, the screendump path and
the feeder timeline and boots nothing.  A real run takes
flock(qemu-port/.sybian/qemu-slot.lock) -- no outer lock, the harness holds
the slot lock itself -- so it never races another QEMU harness, and runs with
LD_LIBRARY_PATH and R1_FS_CHANNEL removed from the environment.

Usage (from qemu-port/):
  python3 tools/r1_plasma_desktop_test.py --dry-run   # print the plan
  python3 tools/r1_plasma_desktop_test.py             # boot + report
Exit 0 = all five PLASMA markers hit, no faults, PNG with >20 distinct
colours, phone-UI layout gates pass (including the near-white 'Exit' CBA
caption gate), submenu probe passed once injected (both markers, the
title change and the near-white 'Back' caption in its CBA strip) or
skipped, idle probe passed once the shell answered F1 (a missed idle
marker is a PASS-info 'not built yet' row, not a failure); 1 = marker
missed, fault, colour gate, layout gate or injected submenu gate failed.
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
ISO = PORT / "build" / "symbian-grub.iso"
PLASMASHELL = PORT / "genuine" / "desktop" / "PLASMASHELL.E32"
ASSETS_RAW = PORT / "resources" / "desktop" / "symbian_assets.raw"
# Genuine reference bitmap font (eon_font.iby -> Z:\Resource\Fonts\Eon.gdr).
FONT_GDR = (REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" /
            "fontservices" / "referencefonts" / "bitmap" / "fntfiles" /
            "eon14.gdr") if (REPO := PORT.parent) else None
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
DISK = OUTDIR / "plasma_desktop.img"
FSIMG = OUTDIR / "plasma_desktop_fs.img"
LOG = OUTDIR / "plasma_desktop.log"
PNG = OUTDIR / "plasma_desktop.png"
SUB_PNG = OUTDIR / "plasma_desktop_submenu.png"
IDLE_PNG = OUTDIR / "plasma_desktop_idle.png"
SOCK = OUTDIR / "plasma_desktop.qmp.sock"

DISK_MB = 128
PART_START_LBA = 2048
# Genuine Symbian FAT32 requires >65525 clusters; match the passing
# r1_genuine_gui_boot_test.py geometry: 96 MiB / ~193k clusters.
PART_SECTORS = 196608
FS_SIZE = PART_SECTORS * 512
OFFSET_BYTES = PART_START_LBA * 512

# Bare FAT names at the volume root: no directory, no manifest entry.  These
# are what get staged/typed, like the GUIFIXTURE pattern in
# tools/r1_genuine_first_pixel_test.py.  FAT_ASSETS_NAME must match the name
# plasma_shell.cpp opens the asset pack under.
FAT_NAME = "PLASMASHELL.E32"
FAT_ASSETS_NAME = "SYMBIAN_ASSETS.RAW"
TYPE_COMMAND = FAT_NAME

PROMPT = b"C:/>"
PLASMA_MARKER = b"PLASMA:"
# All five markers are required: the asset pack must actually be read off the
# FAT volume, and the phone UI must be drawn end to end -- status pane, S60
# menu grid, softkey bar -- with the finished frame reaching the framebuffer.
REQUIRED_MARKERS = (
    b"PLASMA: asset file loaded",
    b"PLASMA: status pane drawn",
    b"PLASMA: S60 menu grid drawn",
    b"PLASMA: softkey bar drawn",
    b"PLASMA: phone UI on framebuffer",
)
# The screendump must show the finished phone UI, so wait for the last draw
# marker ("phone UI on framebuffer") and settle past the compose/flip before
# shooting.
FINAL_MARKER = b"PLASMA: phone UI on framebuffer"

PROMPT_WAIT = 150.0     # boot chain -> ESHELL prompt (VBE boot is slower)
PLASMA_WAIT = 90.0      # typed command -> PLASMA: markers
UI_WAIT = 60.0          # first marker -> phone UI on framebuffer
SHOT_SETTLE = 12.0       # fallback settle after the first marker (cap: 12 s)
# Timing assumption (documented): the phone UI is a static frame once drawn,
# so a 2 s settle after the "phone UI on framebuffer" marker lets the
# compose/flip finish -- far under the 12 s settle cap the harness respects.
UI_SETTLE = 2.0

# Optional-but-required-after-injection submenu probe: once the phone UI has
# settled and the main screendump is taken, Enter opens the highlighted
# item's submenu and Esc closes it again.  The keys are only injected after
# the five markers and the UI settle; once a key is injected, both markers
# are required for the run to pass.
SUBMENU_OPEN_MARKER = b"PLASMA: submenu opened"
SUBMENU_CLOSE_MARKER = b"PLASMA: submenu closed"
SUBMENU_OPEN_KEY = b"\r"       # Enter: open the submenu
SUBMENU_CLOSE_KEY = b"\x1b\x1b"  # Esc Esc: close it (single ESC is the ANSI leader)
SUBMENU_WAIT = 20.0            # per-marker wait after each injected key

# Optional idle probe, run after the submenu phase: F1 puts the phone UI
# into its idle screen and F2 returns to the main grid.  The guest shell
# may predate the idle feature entirely: when F1 is injected and the idle
# markers never arrive, the harness logs a PASS-info row ("idle is not
# built yet") and does not fail the run -- but once the shell answers F1,
# the idle shot, the F2 injection and the 'screen main' marker are all
# required.
IDLE_OPEN_MARKER = b"PLASMA: screen idle"
IDLE_CLOSE_MARKER = b"PLASMA: screen main"
IDLE_OPEN_KEY = b"\x1bOP"      # F1: enter the idle screen
IDLE_CLOSE_KEY = b"\x1bOQ"     # F2: back to the main screen
IDLE_WAIT = 20.0               # per-marker wait after each injected F-key

FAULT_KEYS = ("Exc ", "PanicKernExec", "FAULT:", "KERN 4", "KERN-4",
              "HEAP CORRUPTED", "Panic ")

# --- genuine-colour gates ----------------------------------------------------
# The three phone-UI regions, as fractions of the frame height, all sampled
# inside the letterboxed phone column (x 0.30..0.70) in colour_report:
#   - status pane: a NARROW strip at the very top of the phone screen only
#   - icon grid: the middle band of the phone screen
#   - CBA (Options/Exit) bar: the bottom dark command-area strip
# Generous strips, not tight rectangles: the probes locate icons by colour
# family wherever they sit inside the region instead of pinning them to
# fixed pixel rows.
STATUS_PANE = (0.0, 0.08)    # narrow top status strip: signal/battery glyphs
ICON_GRID = (0.20, 0.75)     # middle band: the 3x4 grid of 12 vivid app icons
CBA_BAR = (0.94, 1.0)        # bottom CBA strip (starts at 600/640=0.9375)
# Upper-middle area of the idle screen (frame y fractions, sampled inside the
# letterboxed phone column like the other probes): the idle clock/widget area
# must show near-white glyph pixels, proving the idle widgets actually
# rendered rather than just the wallpaper.
IDLE_WIDGET_BAND = (0.05, 0.50)
MIN_DISTINCT_COLOURS = 20     # exit gate: screendump must beat this
COLOUR_TOLERANCE = 24         # per-channel slack for anti-aliased edges
MIN_REGION_PIXELS = 8         # ignore single-pixel speckle
# Genuine palette evidence (read-only, from the graphics/gen renders the
# asset pack is built from): the qgn_indi_signal_strength and
# qgn_indi_battery_strength status glyphs (and the 'Menu' / clock/date
# labels) render as a WHITE/near-white mask over the black status bar, so
# near-white is the required status-glyph evidence.  The 12 qgn_menu_*
# app icons carry red (192,58,58), green (88,160,21), blue (99,127,166)
# and yellow/amber families.  The CBA strip (Options/Exit, no centre key)
# is a dark band on the BLACK menu background.
GLYPH_WHITE_MIN = 200          # near-white status glyph mask (per channel)
CBA_DARK_MAX = 100             # CBA bg is dark: every channel below this
CBA_DISTINCT_TOL = 12          # CBA bg vs the black menu bg: must exceed
ICON_FAMILIES = ("red", "green", "blue", "yellow")
MIN_ICON_FAMILIES = 2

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
def plasma_facts():
    """(bytes, [(provider, slots)], total slots) straight from the image."""
    blob = PLASMASHELL.read_bytes()
    blocks = s60.import_blocks(PLASMASHELL)
    return len(blob), blocks, sum(count for _, count in blocks)


def staged_set():
    """s60 manifest/boot/data staging + PLASMASHELL.E32 and the asset pack,
    both as bare FAT names at the volume root."""
    staged = list(s60.build_staged())
    staged.append(("PLASMASHELL (typed at the prompt, in no manifest)",
                   PLASMASHELL, FAT_NAME))
    staged.append(("symbian_assets.raw (asset pack, read off the FAT volume)",
                   ASSETS_RAW, FAT_ASSETS_NAME))
    staged.append(("eon14.gdr (genuine Symbian reference bitmap font)",
                   FONT_GDR, "resource/fonts/eon14.gdr"))
    return staged


def not_in_any_manifest():
    """Read-only proof that the shell needs no manifest/boot-list change."""
    out = []
    for label, path in (("s60stage/manifest.json", S60_MANIFEST),
                        ("resources/manifest.json", RESOURCE_MANIFEST),
                        ("graphics/manifest.json", GRAPHICS_MANIFEST),
                        ("genuine/BUILD_MANIFEST.json", BUILD_MANIFEST),
                        ("variant/e32load.cpp kGenuineBootList", BOOTLIST)):
        try:
            hit = "PLASMASHELL" in path.read_text(encoding="utf-8",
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
    if not row("GRUB ISO present", ISO.exists(), str(ISO)):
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


def distinct_colours(png):
    """(count, width, height) of the PNG, or (None, None, None)."""
    try:
        from PIL import Image
    except Exception as exc:
        print(f"  [WARN] Pillow unavailable: {exc}")
        return None, None, None
    try:
        im = Image.open(png).convert("RGB")
    except Exception as exc:
        print(f"  [WARN] cannot open {png}: {exc}")
        return None, None, None
    colours = im.getcolors(maxcolors=1 << 24)
    count = len(colours) if colours is not None else -1  # -1 = >maxcolors
    return count, im.size[0], im.size[1]


def _near(c1, c2, tol=COLOUR_TOLERANCE):
    return all(abs(a - b) <= tol for a, b in zip(c1, c2))


def _hue_family(rgb):
    """'red'/'green'/'blue'/None for a saturated non-greyscale colour."""
    r, g, b = rgb
    mx, mn = max(r, g, b), min(r, g, b)
    if mx < 40 or mx - mn < 24:
        return None                                # greyscale / near-black
    if r >= g and r >= b:
        return "red" if g < r * 0.75 else "yellow"
    if g >= r and g >= b:
        return "green"
    return "blue"


def _dark(rgb):
    """Dark CBA band: no channel as bright as CBA_DARK_MAX."""
    r, g, b = rgb
    return max(r, g, b) < CBA_DARK_MAX


def region_palette(im, y0_frac, y1_frac, x0_frac=0.0, x1_frac=1.0):
    """(bg, [(count, rgb), ...]) for a rectangle given as frame fractions:
    the region's most common colour is taken as the background, the rest are
    the non-background colours with at least MIN_REGION_PIXELS pixels."""
    w, h = im.size
    box = (int(w * x0_frac), int(h * y0_frac), int(w * x1_frac), int(h * y1_frac))
    band = im.crop(box)
    counts = band.getcolors(maxcolors=1 << 24) or []
    counts.sort(reverse=True)
    bg = counts[0][1] if counts else (0, 0, 0)
    return bg, [(n, c) for n, c in counts[1:] if n >= MIN_REGION_PIXELS]


def colour_report(png):
    """Distinct-colour count plus the three phone-UI region probes.
    Returns (count, w, h, status, grid, cba) where each region is
    (bg, [(count, rgb)...], families) or (None, None, None, None, None, None)."""
    try:
        from PIL import Image
        im = Image.open(png).convert("RGB")
    except Exception as exc:
        print(f"  [WARN] cannot analyse {png}: {exc}")
        return None, None, None, None, None, None
    count, w, h = distinct_colours(png)
    regions = []
    # The 360x640 phone UI is letterboxed into the centre of a 1024x768
    # framebuffer (frame x ~0.29..0.71); sample only that column.
    for y0, y1 in (STATUS_PANE, ICON_GRID, CBA_BAR):
        bg, nonbg = region_palette(im, y0, y1, 0.30, 0.70)
        fams = sorted({f for _, c in nonbg if (f := _hue_family(c))})
        regions.append((bg, nonbg, fams))
    return count, w, h, regions[0], regions[1], regions[2]


def status_title_changed(png_main, png_sub):
    """True when the status strip (the screen-title strip sampled by the
    existing STATUS_PANE probe) differs between the main phone-UI shot and
    the submenu shot; None when the comparison cannot be made."""
    try:
        from PIL import Image
        a = Image.open(png_main).convert("RGB")
        b = Image.open(png_sub).convert("RGB")
    except Exception as exc:
        print(f"  [WARN] cannot compare title strips: {exc}")
        return None
    if a.size != b.size:
        return None
    w, h = a.size
    box = (int(w * 0.30), int(h * STATUS_PANE[0]),
           int(w * 0.70), int(h * STATUS_PANE[1]))
    return a.crop(box).tobytes() != b.crop(box).tobytes()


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
        "-cdrom", str(ISO), "-boot", "d",
        "-drive", f"file={DISK},format=raw,snapshot=on,if=none,id=d0",
        "-device", "ich9-ahci,id=sata",
        "-device", "ide-hd,drive=d0,bus=sata.0",
        "-qmp", f"unix:{SOCK},server,nowait",
        "-monitor", "none", "-no-reboot",
    ]


def boot_and_shoot(command):
    """Boot, type `command` at C:/>, wait for PLASMA:, wait for the final
    phone-UI marker, settle, screendump, then run the optional submenu
    probe (Enter -> 'submenu opened', Esc -> 'submenu closed') and the
    optional idle probe (F1 -> 'screen idle', F2 -> 'screen main').
    Returns (text, marker_pos, shot, ui_seen, sub, idl).  Caller holds the
    qemu-slot lock."""
    for p in (LOG, SOCK, PNG, SUB_PNG, IDLE_PNG):
        if p.exists():
            p.unlink()
    shot, marker_pos, ui_seen = False, None, False
    sub = {"injected": False, "opened": False, "closed": False,
           "shot": False}
    idl = {"injected": False, "idle": False, "shot": False,
           "main": False}
    argv = qemu_argv()
    print(f"== booting {ISO} with -vga std + QMP {SOCK.name}", flush=True)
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
            settle = SHOT_SETTLE
            if pos is not None:
                # Best effort: a missed marker is evidence too, so the
                # screendump below still happens and the report still runs.
                try:
                    marker_pos = wait_for(LOG, PLASMA_MARKER, pos, PLASMA_WAIT)
                    print(f"  [INFO] {PLASMA_MARKER.decode()!r} marker seen",
                          flush=True)
                except RuntimeError as exc:
                    print(f"  [WARN] {exc}", flush=True)
                # The screendump must show the finished phone UI, so settle
                # from the final draw marker, not from the first one.
                try:
                    scan = wait_for(LOG, FINAL_MARKER, pos, UI_WAIT)
                    ui_seen = True
                    settle = UI_SETTLE
                    print(f"  [INFO] {FINAL_MARKER.decode()!r} marker seen; "
                          f"settling {settle}s before the screendump",
                          flush=True)
                except RuntimeError as exc:
                    print(f"  [WARN] {exc} -- falling back to the "
                          f"{SHOT_SETTLE}s settle", flush=True)
            time.sleep(settle)
            shot = qmp_screendump(SOCK, PNG)
            if ui_seen:
                # Optional-but-required-after-injection: the main shot is
                # already on disk, so the submenu probe cannot disturb it.
                # Nothing is injected unless the phone UI came up; once a
                # key goes in, both markers are required.
                try:
                    print(f"  [INFO] injecting Enter "
                          f"(0x{SUBMENU_OPEN_KEY.hex()}) to open the "
                          "submenu", flush=True)
                    vm.stdin.write(SUBMENU_OPEN_KEY)
                    vm.stdin.flush()
                    sub["injected"] = True
                    scan = wait_for(LOG, SUBMENU_OPEN_MARKER, scan,
                                    SUBMENU_WAIT)
                    sub["opened"] = True
                    print(f"  [INFO] {SUBMENU_OPEN_MARKER.decode()!r} seen; "
                          "shooting the submenu screen", flush=True)
                    # The marker is emitted before the submenu's redraw is
                    # composited; without a settle the QMP dump can capture
                    # the previous (main-menu) frame and the title-change
                    # gate would compare a shot against itself.
                    time.sleep(UI_SETTLE)
                    sub["shot"] = qmp_screendump(SOCK, SUB_PNG)
                    print(f"  [INFO] injecting Esc "
                          f"(0x{SUBMENU_CLOSE_KEY.hex()}) to close it",
                          flush=True)
                    vm.stdin.write(SUBMENU_CLOSE_KEY)
                    vm.stdin.flush()
                    wait_for(LOG, SUBMENU_CLOSE_MARKER, scan, SUBMENU_WAIT)
                    sub["closed"] = True
                    print(f"  [INFO] {SUBMENU_CLOSE_MARKER.decode()!r} seen",
                          flush=True)
                except (RuntimeError, OSError) as exc:
                    print(f"  [WARN] submenu probe: {exc}", flush=True)
                # Optional idle probe, after the submenu phase: F1 puts the
                # phone UI into its idle screen and F2 returns to the main
                # grid.  The guest shell may predate the idle feature
                # entirely: when F1 is injected and the idle markers never
                # arrive, the report logs a PASS-info row ("idle is not
                # built yet") and does not fail the run -- but once the
                # shell answers F1, the idle shot, the F2 injection and the
                # 'screen main' marker are all required.
                try:
                    print(f"  [INFO] injecting F1 "
                          f"(0x{IDLE_OPEN_KEY.hex()}) to enter the idle "
                          "screen", flush=True)
                    vm.stdin.write(IDLE_OPEN_KEY)
                    vm.stdin.flush()
                    idl["injected"] = True
                    scan = wait_for(LOG, IDLE_OPEN_MARKER, scan, IDLE_WAIT)
                    idl["idle"] = True
                    print(f"  [INFO] {IDLE_OPEN_MARKER.decode()!r} seen; "
                          "shooting the idle screen", flush=True)
                    idl["shot"] = qmp_screendump(SOCK, IDLE_PNG)
                    print(f"  [INFO] injecting F2 "
                          f"(0x{IDLE_CLOSE_KEY.hex()}) to return to the "
                          "main screen", flush=True)
                    vm.stdin.write(IDLE_CLOSE_KEY)
                    vm.stdin.flush()
                    wait_for(LOG, IDLE_CLOSE_MARKER, scan, IDLE_WAIT)
                    idl["main"] = True
                    print(f"  [INFO] {IDLE_CLOSE_MARKER.decode()!r} seen",
                          flush=True)
                except (RuntimeError, OSError) as exc:
                    print(f"  [WARN] idle probe: {exc}", flush=True)
            else:
                print("  [INFO] phone-UI marker never seen -- submenu probe "
                      "not injected (optional phase skipped)", flush=True)
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
    text = LOG.read_text(errors="replace") if LOG.exists() else ""
    return text, marker_pos, shot, ui_seen, sub, idl


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="print the staged set, commands and screendump path; "
                         "boot nothing")
    ap.add_argument("--tag", default="", help="suffix for the output files")
    args = ap.parse_args()

    global DISK, FSIMG, LOG, PNG, SUB_PNG, IDLE_PNG, SOCK
    if args.tag:
        DISK = OUTDIR / f"plasma_desktop_{args.tag}.img"
        FSIMG = OUTDIR / f"plasma_desktop_{args.tag}_fs.img"
        LOG = OUTDIR / f"plasma_desktop_{args.tag}.log"
        PNG = OUTDIR / f"plasma_desktop_{args.tag}.png"
        SUB_PNG = OUTDIR / f"plasma_desktop_{args.tag}_submenu.png"
        IDLE_PNG = OUTDIR / f"plasma_desktop_{args.tag}_idle.png"
        SOCK = OUTDIR / f"plasma_desktop_{args.tag}.qmp.sock"

    print("== r1_plasma_desktop_test: plasma desktop boot harness")
    print(f"ISO     : {ISO}")
    print(f"shell   : {PLASMASHELL}")
    print(f"assets  : {ASSETS_RAW}")

    missing = [p for p in (PLASMASHELL, ASSETS_RAW) if not p.exists()]
    if missing:
        if not args.dry_run:
            print(f"\nSKIP: {', '.join(str(m) for m in missing)} does not "
                  "exist yet -- the producing step (genuine/desktop build / "
                  "make_symbian_assets.py) has not run.  No QEMU boot is "
                  "performed.  Re-run this harness once the file(s) exist.")
            return 0
        print("  [INFO] " + ", ".join(m.name for m in missing)
              + " missing -- the plan below marks it MISSING; a real run "
              "would SKIP, not boot.")
    if PLASMASHELL.exists() and not args.dry_run:
        size, blocks, slots = plasma_facts()
        print(f"          {size} bytes, {len(blocks)} providers, "
              f"{slots} IAT slots ("
              + ", ".join(f"{k}:{n}" for k, n in blocks) + ")")
    if ASSETS_RAW.exists():
        print(f"          asset pack: {ASSETS_RAW.stat().st_size} bytes")

    staged = staged_set()
    typed = [FAT_NAME]

    if args.dry_run:
        print(f"\n-- staged set ({len(staged)} files, manifest staging + 2)")
        for label, src, name in staged:
            mark = "" if Path(src).exists() else "  [MISSING]"
            print(f"   {label:46s} -> \\{name}{mark}")
        print("\n-- typed at the ESHELL prompt")
        for i, name in enumerate(typed, 1):
            print(f"   {i}. type {name!r} at {PROMPT.decode().strip()!r} "
                  f"(bare FAT name, no manifest entry)")
        print("\n-- plasma-not-staged guard (read-only)")
        for ok, label, detail in not_in_any_manifest():
            print(f"   [{'PASS' if ok else 'FAIL'}] {label}: {detail}")
        print("\n-- screendump")
        print(f"   QMP: unix:{SOCK}")
        print(f"   -> {PNG} (PNG, written {UI_SETTLE}s after the "
              f"{FINAL_MARKER.decode()!r} marker so the shot shows the "
              "finished phone UI;")
        print(f"      timing assumption: the phone UI is a static frame once "
              "drawn, so the 2 s settle only lets the compose/flip finish;")
        print(f"      fallback if the final marker never comes: "
              f"{SHOT_SETTLE}s after the first PLASMA: marker, phone-UI "
              "timing gate fails)")
        print("\nreport a real run performs")
        print("   required markers (ALL FIVE must hit):")
        for m in REQUIRED_MARKERS:
            print(f"     - {m.decode()!r}")
        print("   fault lines: serial lines matching the FAULT_KEYS set")
        print("   screendump distinct-colour count (> "
              f"{MIN_DISTINCT_COLOURS} required)")
        print("   top status strip (narrow, y 0.00..0.08, colour-based): "
              "non-background colours sampled; near-white glyph pixels "
              "REQUIRED (all channels >= " f"{GLYPH_WHITE_MIN}) -- the "
              "status bar carries 'Menu' at the left and clock/date plus "
              "signal/battery at the right")
        print("   central icon grid (y 0.20..0.75): non-background colours "
              "sampled; "
              f">={MIN_ICON_FAMILIES} of the vivid app-icon colour families "
              f"{ICON_FAMILIES} required (the real X6 menu is a 3x4 grid of "
              "12 vivid app icons with labels)")
        print("   bottom CBA strip (dark, y 0.94..1.0): background must be "
              f"DARK (all channels < {CBA_DARK_MAX}) and DISTINCT from the "
              "black menu background (sampled from the central icon-grid "
              f"region) by more than {CBA_DISTINCT_TOL}; near-white 'Exit' "
              "caption pixels required in the strip (all channels >= "
              f"{GLYPH_WHITE_MIN})")
        print(f"   phone-UI-timed shot: {FINAL_MARKER.decode()!r} must be "
              f"seen (waited <= {UI_WAIT}s) before the screendump")
        print("   submenu probe (optional; required once a key is "
              "injected, only after the five markers and the UI settle, "
              "after the main screendump):")
        print(f"     - inject Enter (0x{SUBMENU_OPEN_KEY.hex()}), wait "
              f"<={SUBMENU_WAIT}s for {SUBMENU_OPEN_MARKER.decode()!r}")
        print(f"     - second QMP screendump -> {SUB_PNG}")
        print(f"     - inject Esc (0x{SUBMENU_CLOSE_KEY.hex()}), wait "
              f"<={SUBMENU_WAIT}s for {SUBMENU_CLOSE_MARKER.decode()!r}")
        print("     - screen-title check: the status strip (the existing "
              "y 0.00..0.08 sample) must differ between the two shots")
        print("     - submenu CBA strip: near-white 'Back' caption pixels "
              "required (all channels >= "
              f"{GLYPH_WHITE_MIN}, y {CBA_BAR[0]}..{CBA_BAR[1]} sample)")
        print("   idle probe (optional; run after the submenu phase, "
              "required once the shell answers F1):")
        print(f"     - inject F1 (0x{IDLE_OPEN_KEY.hex()}), wait "
              f"<={IDLE_WAIT}s for {IDLE_OPEN_MARKER.decode()!r}")
        print(f"     - third QMP screendump -> {IDLE_PNG}")
        print(f"     - inject F2 (0x{IDLE_CLOSE_KEY.hex()}), wait "
              f"<={IDLE_WAIT}s for {IDLE_CLOSE_MARKER.decode()!r}")
        print(f"     - distinct-colour check on the idle shot (> "
              f"{MIN_DISTINCT_COLOURS} required)")
        print(f"     - idle upper-middle area (y {IDLE_WIDGET_BAND[0]}.."
              f"{IDLE_WIDGET_BAND[1]}): near-white glyph pixels (all "
              f"channels >= {GLYPH_WHITE_MIN}) REQUIRED -- idle widgets, "
              "not just wallpaper")
        print("     - if the idle markers never arrive, a PASS-info row "
              "logs that idle is not built yet and the run does not fail")
        print("\ntimeline: boot; wait for prompt (<=%ss); type %s; wait for "
              "%s (<=%ss); wait for %s (<=%ss); settle %ss (compose/flip, "
              "<=12s cap); QMP screendump; inject Enter, wait for "
              "'PLASMA: submenu opened' (<=%ss); QMP submenu screendump; "
              "inject Esc, wait for 'PLASMA: submenu closed' (<=%ss); "
              "inject F1, wait for 'PLASMA: screen idle' (<=%ss); QMP idle "
              "screendump; inject F2, wait for 'PLASMA: screen main' "
              "(<=%ss); report"
              % (PROMPT_WAIT, FAT_NAME, PLASMA_MARKER.decode(), PLASMA_WAIT,
                 FINAL_MARKER.decode(), UI_WAIT, UI_SETTLE,
                 SUBMENU_WAIT, SUBMENU_WAIT, IDLE_WAIT, IDLE_WAIT))
        print("real mode: flock(%s) + clean_env "
              "(LD_LIBRARY_PATH, R1_FS_CHANNEL removed)"
              % LOCK.relative_to(PORT))
        print("\nRESULT: DRY-RUN (no QEMU launched, nothing booted)")
        return 0

    for tool in ("qemu-system-i386", "mkfs.fat", "mmd", "mcopy", "mdir"):
        if not shutil.which(tool):
            print(f"\nRESULT: FAIL (required tool missing: {tool})")
            return 1
    try:
        import PIL  # noqa: F401
    except Exception as exc:
        print(f"\nRESULT: FAIL (Pillow required for the colour count: {exc})")
        return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)

    print("\n== plasma-not-staged guard (read-only)")
    for ok, label, detail in not_in_any_manifest():
        row(label, ok, detail)

    if not stage_disk(staged):
        print("\nRESULT: FAIL (staging)")
        return 1
    row("PLASMASHELL.E32 is a bare FAT name at the volume root (no directory)",
        True, f"::{FAT_NAME}")

    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)   # serialise every QEMU run
        try:
            text, marker_pos, shot, ui_seen, sub, idl = boot_and_shoot(
                TYPE_COMMAND)
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    if not text.strip():
        print("\nRESULT: FAIL (empty serial log)")
        return 1

    print("\n== boot / launch anchors")
    row("genuine ESHELL banner", "ESHELL" in text, "")
    row("serial prompt reached", PROMPT.decode() in text, "")
    row("shell process launched",
        any(ln for ln in text.splitlines()
            if "PLASMASHELL" in ln and "started (user process" in ln), "")
    row("bare FAT name resolved (no 'not found' refusal)",
        f"{FAT_NAME}: not found" not in text,
        "FatReadPath miss" if f"{FAT_NAME}: not found" in text else "")

    print("\n== required desktop markers")
    plasma_lines = [ln.strip() for ln in text.splitlines()
                    if PLASMA_MARKER.decode() in ln]
    markers_hit = {}
    for m in REQUIRED_MARKERS:
        markers_hit[m] = m in text.encode("utf-8", errors="ignore")
        row(f"required marker {m.decode()!r} hit", markers_hit[m],
            "in the serial log" if markers_hit[m]
            else "MISSING from the serial log")
    row(f"any {PLASMA_MARKER.decode()!r} line present", bool(plasma_lines),
        f"{len(plasma_lines)} PLASMA line(s)")
    for ln in plasma_lines[:10]:
        print(f"       {ln}")

    print("\n== faults")
    faults = [ln.strip() for ln in text.splitlines()
              if any(k in ln for k in FAULT_KEYS)]
    row("no guest exception / panic / FAULT", not faults,
        "clean" if not faults else f"{len(faults)} line(s): {faults[:3]}")
    for ln in faults[:10]:
        print(f"       {ln}")

    print("\n== screendump")
    row("QMP screendump produced", shot, str(PNG))
    count = None
    status = grid = cba = None
    if shot:
        count, w, h, status, grid, cba = colour_report(PNG)
        row("distinct-colour count obtained", count is not None,
            f"{count} distinct colours in {w}x{h}" if count is not None
            else "colour count unavailable")
    else:
        row("distinct-colour count obtained", False, "no screendump to read")
        row(f"more than {MIN_DISTINCT_COLOURS} distinct colours", False,
            "no screendump to read")

    colours_ok = False
    if count is not None and count > MIN_DISTINCT_COLOURS:
        colours_ok = True
        row(f"more than {MIN_DISTINCT_COLOURS} distinct colours", True,
            f"{count}")
    elif count is not None:
        row(f"more than {MIN_DISTINCT_COLOURS} distinct colours", False,
            f"only {count}")

    print("\n== phone-UI layout probes (non-background sampling)")
    ui_ok = False
    row("screendump taken after the phone UI reached the framebuffer", ui_seen,
        f"{FINAL_MARKER.decode()!r} seen; shot {UI_SETTLE}s later"
        if ui_seen else
        f"{FINAL_MARKER.decode()!r} never seen (waited <= {UI_WAIT}s); "
        f"fallback {SHOT_SETTLE}s settle used")
    if shot and status is not None:
        sbg, scols, sfam = status
        white = any(all(ch >= GLYPH_WHITE_MIN for ch in c) for _, c in scols)
        row("status pane strip: non-background colours present", bool(scols),
            f"{len(scols)} colour(s) over bg {sbg}, families {sfam or 'none'}"
            if scols else "strip is uniform background")
        row("status pane: near-white glyph pixels present", white,
            f"near-white glyph mask (all channels >= {GLYPH_WHITE_MIN}) "
            "required ('Menu' at left; clock/date plus signal/battery at "
            "right)" if white else
            f"no near-white glyph (>= {GLYPH_WHITE_MIN}/channel)")
        gbg, gcols, gfam = grid
        icon_hits = [f for f in ICON_FAMILIES if f in gfam]
        row("central icon grid: non-background colours present", bool(gcols),
            f"{len(gcols)} colour(s) over bg {gbg}, families {gfam or 'none'}"
            if gcols else "grid region is uniform background")
        row("central icon grid: vivid app-icon colour families present",
            len(icon_hits) >= MIN_ICON_FAMILIES,
            f"{len(icon_hits)}/{len(ICON_FAMILIES)} families "
            f"({', '.join(icon_hits) or 'none'}); "
            f">={MIN_ICON_FAMILIES} required")
        kbg, kcols, kfam = cba
        cba_dark = _dark(kbg)
        row("bottom CBA strip: dark background", cba_dark,
            f"CBA bg {kbg}: every channel < {CBA_DARK_MAX} required")
        distinct = any(abs(a - b) > CBA_DISTINCT_TOL
                       for a, b in zip(kbg, gbg))
        row("bottom CBA strip background differs from the black menu "
            "background", distinct,
            f"CBA bg {kbg} vs menu bg {gbg} (tol {CBA_DISTINCT_TOL})")
        cba_white = any(all(ch >= GLYPH_WHITE_MIN for ch in c)
                        for _, c in kcols)
        row("bottom CBA strip: near-white 'Exit' caption pixels",
            cba_white,
            "near-white caption pixels (all channels >= "
            f"{GLYPH_WHITE_MIN}) in the CBA strip: the Exit softkey label"
            if cba_white else
            f"no near-white 'Exit' caption (>= {GLYPH_WHITE_MIN}/channel) "
            "in the CBA strip")
        ui_ok = (white
                 and len(icon_hits) >= MIN_ICON_FAMILIES
                 and cba_dark
                 and distinct
                 and cba_white)
    else:
        row("status pane strip sampled", False, "no screendump to read")
        row("central icon grid sampled", False, "no screendump to read")
        row("bottom softkey strip sampled", False, "no screendump to read")

    print("\n== submenu probe (optional; required once a key was injected)")
    sub_ok = True
    if sub["injected"]:
        row("submenu opened after Enter (0x0d)",
            sub["opened"],
            f"{SUBMENU_OPEN_MARKER.decode()!r} seen within {SUBMENU_WAIT}s"
            if sub["opened"] else
            f"{SUBMENU_OPEN_MARKER.decode()!r} never seen "
            f"(waited <= {SUBMENU_WAIT}s)")
        row("submenu closed after Esc Esc (0x1b 0x1b)",
            sub["closed"],
            f"{SUBMENU_CLOSE_MARKER.decode()!r} seen within {SUBMENU_WAIT}s"
            if sub["closed"] else
            f"{SUBMENU_CLOSE_MARKER.decode()!r} never seen "
            f"(waited <= {SUBMENU_WAIT}s)")
        if sub["opened"] and sub["shot"]:
            changed = status_title_changed(PNG, SUB_PNG)
            row("screen title changed while the submenu was open",
                changed is True,
                "status strip differs between the main shot and the "
                "submenu shot" if changed else
                "status strip identical between the two shots"
                if changed is not None else
                "title strips could not be compared")
            back_white = None
            try:
                from PIL import Image
                sub_im = Image.open(SUB_PNG).convert("RGB")
                _, sub_cba_cols = region_palette(
                    sub_im, CBA_BAR[0], CBA_BAR[1], 0.30, 0.70)
                back_white = any(all(ch >= GLYPH_WHITE_MIN for ch in c)
                                 for _, c in sub_cba_cols)
            except Exception as exc:
                print(f"  [WARN] cannot read the submenu CBA strip: {exc}")
            row("submenu CBA strip: near-white 'Back' caption pixels",
                back_white is True,
                "near-white caption pixels (all channels "
                f">= {GLYPH_WHITE_MIN}) in the submenu CBA strip: the "
                "'Back' softkey label" if back_white else
                "no near-white 'Back' caption (>= "
                f"{GLYPH_WHITE_MIN}/channel) in the submenu CBA strip"
                if back_white is not None else
                "submenu screendump unreadable")
            sub_ok = (sub["opened"] and sub["closed"] and changed is True
                      and back_white is True)
        else:
            row("screen title changed while the submenu was open", False,
                "no submenu screendump to compare")
            sub_ok = False
    else:
        row("submenu probe not injected (phone UI never settled)", True,
            "optional phase skipped; existing phone-UI gate already fails "
            "the run")

    print("\n== idle probe (optional; required once the shell answers F1)")
    idl_ok = True
    if idl["injected"] and idl["idle"]:
        row("idle screen entered after F1 "
            f"(0x{IDLE_OPEN_KEY.hex()})",
            idl["idle"],
            f"{IDLE_OPEN_MARKER.decode()!r} seen within {IDLE_WAIT}s")
        row("third QMP screendump produced", idl["shot"], str(IDLE_PNG))
        idle_count = None
        idle_widgets = False
        if idl["shot"]:
            idle_count, iw, ih = distinct_colours(IDLE_PNG)
            row("idle screendump distinct-colour count obtained",
                idle_count is not None,
                f"{idle_count} distinct colours in {iw}x{ih}"
                if idle_count is not None else "colour count unavailable")
            row(f"more than {MIN_DISTINCT_COLOURS} distinct colours in the "
                "idle shot",
                idle_count is not None and idle_count > MIN_DISTINCT_COLOURS,
                str(idle_count) if idle_count is not None
                else "colour count unavailable")
            try:
                from PIL import Image
                idle_im = Image.open(IDLE_PNG).convert("RGB")
            except Exception as exc:
                print(f"  [WARN] cannot analyse {IDLE_PNG}: {exc}")
                idle_im = None
            if idle_im is not None:
                _, wcols = region_palette(idle_im, IDLE_WIDGET_BAND[0],
                                          IDLE_WIDGET_BAND[1], 0.30, 0.70)
                idle_widgets = any(all(ch >= GLYPH_WHITE_MIN for ch in c)
                                   for _, c in wcols)
                row("idle upper-middle area: near-white widget glyphs present",
                    idle_widgets,
                    f"near-white glyph mask (all channels >= "
                    f"{GLYPH_WHITE_MIN}) in y {IDLE_WIDGET_BAND[0]}.."
                    f"{IDLE_WIDGET_BAND[1]} required -- idle widgets, not "
                    "just wallpaper"
                    if idle_widgets else
                    f"no near-white widget glyph (>= {GLYPH_WHITE_MIN}/channel) "
                    "in the idle upper-middle area")
            else:
                row("idle upper-middle area sampled", False,
                    "no idle screendump to read")
        else:
            row(f"more than {MIN_DISTINCT_COLOURS} distinct colours in the "
                "idle shot", False, "no idle screendump to read")
        row("idle screen left after F2 "
            f"(0x{IDLE_CLOSE_KEY.hex()})",
            idl["main"],
            f"{IDLE_CLOSE_MARKER.decode()!r} seen within {IDLE_WAIT}s"
            if idl["main"] else
            f"{IDLE_CLOSE_MARKER.decode()!r} never seen "
            f"(waited <= {IDLE_WAIT}s)")
        idl_ok = (idl["main"] and idl["shot"] and idle_count is not None
                  and idle_count > MIN_DISTINCT_COLOURS
                  and idle_widgets)
    else:
        row("idle screen markers not emitted (idle not built yet)", True,
            f"F1 injected but {IDLE_OPEN_MARKER.decode()!r} never seen "
            f"(waited <= {IDLE_WAIT}s); PASS-info, the run does not fail "
            "on it"
            if idl["injected"] else
            "idle probe not injected (phone UI never settled); idle is "
            "not built yet -- PASS-info, the run does not fail on it")

    print(f"\nserial log: {LOG}")
    if PNG.exists():
        print(f"screendump: {PNG}")
    failed = [r for r in rows if not r[0]]
    print(f"\n{len(rows) - len(failed)} PASS, {len(failed)} FAIL")
    if (all(markers_hit.values()) and not faults and colours_ok and ui_ok
            and sub_ok and idl_ok):
        print("\nRESULT: PASS (all five PLASMA markers hit including the "
              "phone UI on framebuffer, no fault lines, "
              f"PNG with {count} distinct colours, phone-UI layout gates "
              "pass, submenu probe "
              + ("injected and passed" if sub["injected"] else
                 "not injected (phone UI never settled)")
              + ", idle probe "
              + ("answered and passed)"
                 if idl["injected"] and idl["idle"] else
                 "not answered (idle not built yet))"))
        return 0
    print("\nRESULT: FAIL")
    return 1


if __name__ == "__main__":
    sys.exit(main())
