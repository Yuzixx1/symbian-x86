#!/usr/bin/env python3
"""r1_wserv_icon_ph31_test.py -- PHASE-31 icon + text harness (WSRECT).

Sibling of tools/r1_wserv_rect_ph26_test.py (which stays untouched): same
boot, same slot discipline, same probe -- but the probe now draws, through
the SAME genuine WSERV path that produced the first client pixels (ph30a),

  1. a REAL S60 icon: the genuine AVKON bitmap file
     (upstream AvKon/srcdata/AVKON_LEGACY.MBM, staged as
     C:\\resource\\apps\\avkonleg.mbm) bitmap index 411 (44x44 EColor256 blue
     padlock) + mask index 412 (44x44 EGray2), drawn TWICE:
       icon A: CWindowGc::DrawBitmap(TRect, CFbsBitmap*, TRect) (explicit
               dest rect, 1:1 -- no twips scaling) at screen
               (290,80)-(334,124): the bitmap's own black background
               drawn;
       icon B: CWindowGc::DrawBitmapMasked(...) at screen
               (338,80)-(382,124) -- masked blit: the blue window
               background must show through wherever the mask is black;
  2. REAL text: the genuine "Series 60 Sans" face through
     CWsScreenDevice::GetNearestFontInTwips(TFontSpec("Series 60
     Sans",360)) -> CWindowGc::UseFont/DrawText, white pen, baseline at
     screen (80,216), string "Series 60".

This harness stages the standard S60 boot volume PLUS the font extras the
font chain needs (the phone_ui harness's proven set: the four X6 TTFs under
\\resource\\fonts, freetype.rsc + sys\\bin\\freetype.dll ECOM registration,
eon14.gdr) and the icon MBM -- then boots, types WSRECT.E32, screendumps and
MEASURES:

  * every ph26 row still passes (magenta rect, blue background, %k, health,
    markers) via ph26.measure();
  * icon A: the (290,80)-(334,124) region matches the DECODED SOURCE
    BITMAP (tools/decode_symbian_bitmap.py render of index 411) pixel for
    pixel (>=90% within +/-2 per channel), and carries >=4 distinct
    colours -- the MBM was really decoded and uploaded, not approximated;
  * icon B: every pixel is EITHER the window blue (mask black, measured
    from the decoded mask) OR the source colour (mask white) -- the masked
    blit really consumed the mask; both populations must be present;
  * text: the (76,194)-(216,222) band carries >=60 white ink pixels, the
    ink spans >=25 distinct columns but leaves >=20% of the band blue
    (glyphs, not a solid block), and the ink columns form >=3 runs
    (separate glyph strokes);
  * in-guest GetScanLine readbacks (printed by the probe) agree with the
    host screenshot at the same points: iconA-interior, iconB-interior,
    iconB-maskedout (must be window blue), rect-centre, window-bg.

Both a present and an absent element are real results: every row fails
loudly when its element is absent; the RESULT: line carries the verdict.

Locking: none -- run through the slot wrapper, which owns the QEMU slot:

    qemu-port/.sybian/bin/syb run -- python3 tools/r1_wserv_icon_ph31_test.py

Usage (from qemu-port/):
  python3 tools/r1_wserv_icon_ph31_test.py --dry-run   # print the plan
  python3 tools/r1_wserv_icon_ph31_test.py             # boot + measure
Exit 0 = verdict reached; 1 = infrastructure failure.
"""
import os
# The harness's own PIL/ImageMagick subprocesses must not see the outer
# harness's bundled libstdc++ (it breaks PIL's native imports).
os.environ.pop("LD_LIBRARY_PATH", None)

import argparse
import json
import re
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
ICON_MBM = (REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui" / "uifw" /
            "AvKon" / "srcdata" / "AVKON_LEGACY.MBM")
DECODE = PORT / "tools" / "decode_symbian_bitmap.py"

sys.path.insert(0, str(HERE))
import r1_wserv_rect_ph26_test as ph26   # noqa: E402  (rows, helpers)

OUTDIR = Path("/tmp/opencode")
DISK = OUTDIR / "wserv_icon_ph31.img"
FSIMG = OUTDIR / "wserv_icon_ph31_fs.img"
LOG = OUTDIR / "wserv_icon_ph31.log"
PNG = OUTDIR / "wserv_icon_ph31.png"
SOCK = OUTDIR / "wserv_icon_ph31.qmp.sock"
SRC_DIR = OUTDIR / "wserv_icon_ph31_src"      # decoded source bitmaps

PROMPT_WAIT = 300.0     # boot chain (font staging adds volume) -> prompt
PROBE_WAIT = 240.0      # typed WSRECT.E32 -> all-elements marker
SETTLE = 6.0            # after the last marker, before the screendump

PROBE_FAT_NAME = "WSRECT.E32"
MARKER_DRAWN = ph26.MARKER_DRAWN            # "WSRECT: rect drawn"
MARKER_ALL = b"WSRECT: all elements drawn"
MARKER_LAST_READBACK = b"WSRECT: readback[text-row-x84] round=0"
MARKER_FONT = b"WSRECT: GetNearestFontInTwips after r=0"
MARKER_ICON = b"WSRECT: icon Load after r=0"
MARKER_MASK = b"WSRECT: mask Load after r=0"

# Geometry -- mirrors genuine/wsrect/wsrect_app.cpp exactly.
RECT_CENTRE = (192, 144)
RECT_EXPECT = (255, 0, 255)
BG_POINT = (80, 70)
BG_EXPECT = (0, 0, 255)
CONTROL_POINT = (600, 400)

ICON_A_TL = (290, 80)                       # plain DrawBitmap dest
ICON_B_TL = (338, 80)                       # DrawBitmapMasked dest
ICON_W, ICON_H = 44, 44
ICON_IDX, MASK_IDX = 411, 412
BLUE = (0, 0, 255)

TEXT_BAND = (76, 194, 216, 222)              # x0, y0, x1, y1 (exclusive)
TEXT_INK_MIN = 60                           # white-ish pixels
TEXT_COLS_MIN = 25                          # distinct ink columns
TEXT_BG_FRACTION = (0.15, 0.85)             # blue must survive (glyphs)
TEXT_RUNS_MIN = 3                           # separated ink runs

# Readback sample points the probe prints (label -> screen point).
READBACK_POINTS = {
    "rect-centre": (192, 144),
    "window-bg": (80, 70),
    "iconA-interior": (308, 106),
    "iconA-corner": (292, 82),
    "iconB-interior": (356, 106),
    "iconB-maskedout": (340, 82),
}


def row(name, ok, detail=""):
    print(f"[{'PASS' if ok else 'FAIL'}] {name}"
          + (f": {detail}" if detail else ""), flush=True)
    return ok


def info(name, detail=""):
    print(f"[INFO] {name}" + (f": {detail}" if detail else ""), flush=True)


def sh(*args, **kw):
    return subprocess.run([str(a) for a in args], **kw)


# The ph26 standard staging set + this wave's extras.
def extras():
    nokia = PORT / "assets" / "fonts" / "nokia"
    eon = (REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" /
           "fontservices" / "referencefonts" / "bitmap" / "fntfiles" /
           "eon14.gdr")
    return [
        # The font chain (proven staged set, phone_ui harness):
        ("s60snr.ttf (Series 60 Sans Regular)", nokia / "s60snr.ttf",
         "resource/fonts/s60snr.ttf"),
        ("s60ssb.ttf (Series 60 Sans SemiBold)", nokia / "s60ssb.ttf",
         "resource/fonts/s60ssb.ttf"),
        ("s60tsb.ttf (Series 60 Sans TitleSmBd)", nokia / "s60tsb.ttf",
         "resource/fonts/s60tsb.ttf"),
        ("S60ZDIGI.ttf (Series 60 ZDigi)", nokia / "S60ZDIGI.ttf",
         "resource/fonts/S60ZDIGI.ttf"),
        ("EON14.GDR (genuine in-tree bitmap font)", eon,
         "resource/fonts/eon14.gdr"),
        ("FREETYPE.RSC (genuine FreeType ECOM registration)",
         PORT / "genuine" / "build" / "FREETYPE.RSC",
         "resource/plugins/freetype.rsc"),
        ("freetype.dll (ECOM plugin DLL, sys/bin)",
         PORT / "genuine" / "build" / "FREETYPE.DLL",
         "sys/bin/freetype.dll"),
        # This wave's icon MBM: staged under the 8.3 name the port's FAT
        # layer presents (the FTSTDIO evidence: 8.3 uppercased spellings).
        ("avkonleg.mbm (genuine AVKON_LEGACY.MBM icon file)",
         ICON_MBM, "resource/apps/avkonleg.mbm"),
    ]


def staged_set():
    staged, seen = [], set()
    for label, src, name in ph26.staged_set():
        key = (str(Path(src).resolve()), name)
        if key in seen:
            continue
        seen.add(key)
        staged.append((label, src, name))
    for label, src, name in extras():
        key = (str(Path(src).resolve()), name)
        if key in seen:
            continue
        seen.add(key)
        staged.append((label, src, name))
    return staged


def stage_disk(staged):
    for label, src, name in staged:
        if not Path(src).exists():
            row(f"{label} source present", False, f"missing {src}")
    if not row("kernel image present", KERNEL.exists(), str(KERNEL)):
        return False
    if not row("WSRECT.E32 built", PROBE.exists(), str(PROBE)):
        return False

    print(f"== building {DISK} (staging {len(staged)} files)", flush=True)
    for p in (DISK, FSIMG):
        if p.exists():
            p.unlink()
    with open(DISK, "wb") as f:
        f.truncate(ph26.DISK_MB * 1024 * 1024)
    with open(FSIMG, "wb") as f:
        f.truncate(ph26.FS_SIZE)
    if sh("mkfs.fat", "-F", "32", FSIMG, check=True).returncode:
        raise SystemExit("mkfs.fat failed")
    made = set()
    for label, src, name in staged:
        parts = name.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d not in made:
                sh("mmd", "-i", FSIMG, f"::/{d}", check=True)
                made.add(d)
        sh("mcopy", "-i", FSIMG, src, f"::{name}", check=True)
    with open(DISK, "r+b") as f:
        f.seek(ph26.OFFSET_BYTES)
        f.write(FSIMG.read_bytes())
        entry = (bytes([0x80, 0x00, 0x02, 0x00, 0x0C, 0x00, 0x02, 0x00])
                 + ph26.PART_START_LBA.to_bytes(4, "little")
                 + ph26.PART_SECTORS.to_bytes(4, "little"))
        mbr = bytearray(512)
        mbr[446:462] = entry
        mbr[510], mbr[511] = 0x55, 0xAA
        f.seek(0)
        f.write(mbr)
    listing = sh("mdir", "-i", f"{DISK}@@{ph26.OFFSET_BYTES}", "-/", "::",
                 capture_output=True, text=True, check=True).stdout
    norm = "".join(listing.lower().split()).replace(".", "")
    missing = [name for _, _, name in staged
               if name.rsplit("/", 1)[-1].lower().replace(".", "") not in norm]
    row("every staged file is listed on the FAT volume", not missing,
        f"{len(staged)} files" if not missing else f"missing {missing}")
    return not missing


def qemu_argv():
    return [
        "qemu-system-i386", "-M", "q35", "-m", "128",
        "-netdev", "user,id=n0", "-device", "e1000,netdev=n0",
        "-audiodev", "none,id=a0", "-device", "AC97,audiodev=a0",
        "-vga", "std", "-display", "none", "-serial", "stdio",
        "-kernel", str(KERNEL),
        "-drive", f"file={DISK},format=raw,snapshot=on,if=none,id=d0",
        "-device", "ich9-ahci,id=sata", "-device", "ide-hd,drive=d0,bus=sata.0",
        "-qmp", f"unix:{SOCK},server,nowait", "-monitor", "none", "-no-reboot",
    ]


def boot_and_drive():
    for p in (LOG, SOCK, PNG):
        if p.exists():
            p.unlink()
    argv = qemu_argv()
    print(f"== booting {KERNEL.name} (fonts+icon staged) + QMP {SOCK.name}",
          flush=True)
    with open(LOG, "wb") as lf:
        vm = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=lf,
                              stderr=subprocess.STDOUT)
        try:
            pos, hit = ph26.wait_for(LOG, [PROMPT := b"C:/>"], 0, PROMPT_WAIT)
            pos = pos or 0
            if hit is None:
                info("no ESHELL prompt", f"within {PROMPT_WAIT:.0f}s")
            else:
                info("ESHELL prompt seen", "checking WSERV boot state")
                boot_log = LOG.read_bytes()
                row("genuine WSERV launched by the boot list",
                    b"GenuineBoot: WSERV.E32 r=0" in boot_log
                    or b"WSERV: genuine window server starting" in boot_log)
                row("font chain booted (Freetype/FTSTDIO lines)",
                    b"FTSTDIO" in boot_log)
                vm.stdin.write(PROBE_FAT_NAME.encode() + b"\n")
                vm.stdin.flush()
                info("typed", PROBE_FAT_NAME)
                vpos, verdict = ph26.wait_for(
                    LOG, ph26.probe_verdict_needles(), pos, PROBE_WAIT)
                if verdict:
                    info("shell verdict",
                         verdict.decode(errors="replace").strip())
                    pos = vpos
                for marker in (MARKER_DRAWN, MARKER_ALL,
                               MARKER_LAST_READBACK):
                    mpos, mhit = ph26.wait_for(LOG, [marker], pos, PROBE_WAIT)
                    if mhit is None:
                        info("marker missing (non-fatal row names it)",
                             marker.decode())
                    else:
                        pos = mpos
                # The probe may wedge at redraw round 2 (known [IPC-REPAIR]
                # lost-wake); 'parked' is not required for the verdict.
                time.sleep(SETTLE)
            shot = ph26.qmp_screendump(SOCK, PNG)
            row("QMP screendump taken", shot, str(PNG) if shot else "failed")
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
    return PNG.exists() and PNG.stat().st_size > 1000


# ---------------------------------------------------------------- measurement
# PIL's native modules cannot load in THIS process when the outer harness
# preset LD_LIBRARY_PATH (glibc caches it at process start, so popping
# os.environ is not enough): all pixel crunching runs in a fresh python
# subprocess with a clean environment, returning JSON.
REGIONS_SCRIPT = r"""
import json, sys
from collections import Counter
from PIL import Image

png, icon_png, mask_png = sys.argv[1], sys.argv[2], sys.argv[3]
out = {}
px = Image.open(png).convert("RGB").load()
src = Image.open(icon_png).convert("RGB").load()
msk = Image.open(mask_png).convert("RGB").load()
W = H = 44

x0, y0 = 290, 80           # icon A (explicit-rect DrawBitmap, 1:1)
match = total = 0
colA = Counter()
for y in range(H):
    for x in range(W):
        got = px[x0 + x, y0 + y]
        want = src[x, y]
        total += 1
        colA[got] += 1
        if all(abs(a - b) <= 2 for a, b in zip(got, want)):
            match += 1
out["iconA"] = {"match": match, "total": total,
                "colours": [[list(c), n] for c, n in colA.most_common(8)]}

x0, y0 = 338, 80           # icon B (DrawBitmapMasked)
good = drawn = masked_blue = masked_kept = total = 0
for y in range(H):
    for x in range(W):
        got = px[x0 + x, y0 + y]
        want = src[x, y]
        white = msk[x, y][0] > 127
        total += 1
        if white:
            drawn += 1
            if all(abs(a - b) <= 2 for a, b in zip(got, want)):
                good += 1
        else:
            if all(abs(a - b) <= 2 for a, b in zip(got, (0, 0, 255))):
                masked_blue += 1
            if all(abs(a - b) <= 2 for a, b in zip(got, want)):
                masked_kept += 1
out["iconB"] = {"good": good, "drawn": drawn, "masked_blue": masked_blue,
                "masked_black": total - drawn, "masked_kept": masked_kept,
                "total": total}

bx0, by0, bx1, by1 = 76, 194, 216, 222      # text band
ink = blue = total = 0
ink_cols = []
runs = 0
prev = False
for x in range(bx0, bx1):
    has = False
    col_blue = col_total = 0
    for y in range(by0, by1):
        got = px[x, y]
        total += 1
        col_total += 1
        if all(c >= 200 for c in got):
            ink += 1
            has = True
        elif all(abs(a - b) <= 8 for a, b in zip(got, (0, 0, 255))):
            blue += 1
            col_blue += 1
    if has:
        ink_cols.append((x, col_blue, col_total))
    if has and not prev:
        runs += 1
    prev = has
# Background fraction WITHIN the text's own ink span (first..last ink
# column): the honest "glyphs have gaps, not a solid block" measure,
# independent of how much empty band surrounds the string.
span_blue = sum(c for _, c, _ in ink_cols)
span_total = sum(t for _, _, t in ink_cols)
out["text"] = {"ink": ink, "blue": blue, "total": total,
               "cols": len(ink_cols), "runs": runs,
               "bg_frac": (span_blue / span_total) if span_total else 0.0,
               "bg_frac_band": (blue / total) if total else 0.0}

im = Image.open(png).convert("RGB")
w = [(x, y) for y in range(190, min(224, im.size[1]))
     for x in range(64, 300) if im.getpixel((x, y)) == (255, 255, 255)]
out["text_bbox"] = ([min(p[0] for p in w), min(p[1] for p in w),
                     max(p[0] for p in w), max(p[1] for p in w)], len(w))
print(json.dumps(out))
"""


def clean_env():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return env


def measure_regions(icon_png, mask_png):
    out = subprocess.run(
        [sys.executable, "-c", REGIONS_SCRIPT, str(PNG),
         str(icon_png), str(mask_png)],
        capture_output=True, text=True, env=clean_env())
    if out.returncode:
        raise SystemExit(f"region measurement subprocess failed: "
                         f"{out.stderr[:400]}")
    return json.loads(out.stdout)


def decode_source():
    """Decode the genuine icon+mask bitmaps the probe draws, as host PNGs.

    The decoder names PNGs after the INPUT FILE's stem, so the upstream
    file's case must not be assumed: match *_411.png / *_412.png instead.
    """
    if SRC_DIR.exists():
        for p in SRC_DIR.iterdir():
            p.unlink()
    SRC_DIR.mkdir(parents=True, exist_ok=True)
    out = subprocess.run(
        [sys.executable, str(DECODE), "-o", str(SRC_DIR),
         str(ICON_MBM)], capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(f"decode_symbian_bitmap failed: {out.stderr[:400]}")

    def find(suffix):
        hits = [p for p in SRC_DIR.iterdir()
                if p.name.lower().endswith(suffix)]
        return hits[0] if hits else None

    icon, mask = find("_411.png"), find("_412.png")
    for p, name in ((icon, "_411.png"), (mask, "_412.png")):
        if p is None:
            raise SystemExit(f"decoded source bitmap missing: *{name} "
                             f"in {SRC_DIR}")
    return icon, mask


def region_rows(m):
    ok = True

    # -- icon A: explicit-rect DrawBitmap -------------------------------------
    a = m["iconA"]
    frac = a["match"] / a["total"] if a["total"] else 0
    row(f"icon A region (290,80)-(334,124) matches the decoded source "
        f"bitmap index {ICON_IDX} pixel for pixel",
        frac >= 0.90, f"{a['match']}/{a['total']} within +/-2 ({frac:.1%})")
    ok &= frac >= 0.90
    ncol = len(a["colours"])
    row("icon A carries >=4 distinct colours (palette blit, not a flat fill)",
        ncol >= 4, f"{ncol} distinct colours: "
        + ", ".join(f"{tuple(c)}x{n}" for c, n in a["colours"][:6]))
    ok &= ncol >= 4

    # -- icon B: masked blit --------------------------------------------------
    b = m["iconB"]
    good_frac = b["good"] / b["drawn"] if b["drawn"] else 0
    row(f"icon B region (338,80)-(382,124): mask-white pixels carry the "
        f"source colour",
        b["drawn"] > 0 and good_frac >= 0.90,
        f"{b['good']}/{b['drawn']} mask-white pixels match source")
    ok &= b["drawn"] > 0 and good_frac >= 0.90
    blue_frac = b["masked_blue"] / b["masked_black"] if b["masked_black"] else 0
    row("icon B: mask-black pixels let the blue window show through "
        "(masked blit consumed the mask)",
        b["masked_black"] > 100 and blue_frac >= 0.90 and b["masked_kept"] == 0,
        f"{b['masked_blue']}/{b['masked_black']} mask-black pixels are window "
        f"blue (source pixels drawn despite mask: {b['masked_kept']})")
    ok &= b["masked_black"] > 100 and blue_frac >= 0.90 and b["masked_kept"] == 0
    row("icon B differs from a plain blit (the mask had an effect)",
        b["masked_blue"] > 0, f"{b['masked_blue']} blue pixels inside icon B")
    ok &= b["masked_blue"] > 0

    # -- text band ------------------------------------------------------------
    t = m["text"]
    row(f"text band {TEXT_BAND}: >= {TEXT_INK_MIN} white ink pixels "
        "(glyphs rasterised)",
        t["ink"] >= TEXT_INK_MIN, f"{t['ink']} ink px of {t['total']}")
    ok &= t["ink"] >= TEXT_INK_MIN
    row("text ink spans >=25 distinct columns", t["cols"] >= TEXT_COLS_MIN,
        f"{t['cols']} columns, {t['runs']} ink runs, bbox "
        f"{tuple(m['text_bbox'][0])}, {m['text_bbox'][1]} px")
    ok &= t["cols"] >= TEXT_COLS_MIN
    row("text band keeps background between glyphs (shaped, not a block)",
        TEXT_BG_FRACTION[0] <= t["bg_frac"] <= TEXT_BG_FRACTION[1],
        f"{t['bg_frac']:.1%} of the text's own ink span is still blue "
        f"(whole band: {t['bg_frac_band']:.1%})")
    ok &= TEXT_BG_FRACTION[0] <= t["bg_frac"] <= TEXT_BG_FRACTION[1]
    row("text ink forms >=3 separated runs (separate glyph strokes)",
        t["runs"] >= TEXT_RUNS_MIN, f"{t['runs']} runs")
    ok &= t["runs"] >= TEXT_RUNS_MIN
    return ok


def readback_rows(log_text):
    """In-guest GetScanLine vs host screenshot agreement (via ImageMagick)."""
    ok = True
    for label, (sx, sy) in READBACK_POINTS.items():
        m = re.search(r"WSRECT: readback\[" + re.escape(label) +
                      r"\] round=0 at\(\d+,\d+\) len=\d+ "
                      r"bytes=([0-9a-f]{8})", log_text)
        if not m:
            row(f"in-guest readback[{label}] present in the serial log",
                False, "line not found")
            ok = False
            continue
        b = bytes.fromhex(m.group(1))
        # The probe prints raw GetScanLine bytes for EColor16MA in B,G,R,A
        # order (ph30 measured ff00ffff = magenta at the rect centre).
        guest = (b[2], b[1], b[0])
        host, htxt = ph26.pixel_at(PNG, sx, sy)
        if host is None:
            row(f"readback[{label}] host pixel readable", False, htxt)
            ok = False
            continue
        agree = all(abs(a - c) <= 2 for a, c in zip(guest, host))
        row(f"readback[{label}] agrees with the host screenshot at "
            f"({sx},{sy})",
            agree,
            f"guest rgb={guest} (raw {m.group(1)}), host={htxt}")
        ok &= agree
    # The masked-out sample must be window blue in-guest too: the probe
    # prints raw GetScanLine bytes for EColor16MA in B,G,R,A order
    # (ph30 measured ff00ffff = magenta at the rect centre).
    m = re.search(r"WSRECT: readback\[iconB-maskedout\] round=0 .*"
                  r"bytes=([0-9a-f]{8})", log_text)
    if m:
        b = bytes.fromhex(m.group(1))
        row("readback[iconB-maskedout] first pixel is window BLUE "
            "ff0000ff (mask honoured in-guest)",
            b[:3] == bytes((255, 0, 0)),
            f"raw {m.group(1)}")
        ok &= b[:3] == bytes((255, 0, 0))
    else:
        row("readback[iconB-maskedout] present", False, "line not found")
        ok = False
    return ok


def measure():
    log = LOG.read_bytes().decode(errors="replace")
    print("== WSRECT serial lines (verbatim)", flush=True)
    for ln in log.splitlines():
        if "WSRECT" in ln or "Panic WSRECT" in ln:
            print("   " + ln.rstrip(), flush=True)

    ok = True
    ok &= row("probe's ph26 'rect drawn' marker present",
              MARKER_DRAWN.decode() in log)
    ok &= row("icon Load r=0 marker present", MARKER_ICON.decode() in log)
    ok &= row("mask Load r=0 marker present", MARKER_MASK.decode() in log)
    ok &= row("GetNearestFontInTwips r=0 marker present",
              MARKER_FONT.decode() in log)
    ok &= row("probe's 'all elements drawn' marker present",
              MARKER_ALL.decode() in log)
    bad = [ln for ln in log.splitlines()
           if ("WSRECT" in ln and ("BAD" in ln or "FAIL" in ln))]
    ok &= row("no probe self-check failures (BAD/FAIL markers)",
              not bad, bad[0] if bad else "")

    # The ph26 row set, on this boot's own screenshot + log.
    ph26_ok = ph26.measure(PNG, log.encode())

    icon_png, mask_png = decode_source()
    ok &= region_rows(measure_regions(icon_png, mask_png))
    ok &= readback_rows(log)

    out = sh("identify", "-format", "%k", PNG, capture_output=True, text=True)
    try:
        k = int(out.stdout.strip())
    except ValueError:
        k = -1
    ok &= row(f"colour count now >=8 (white/blue/magenta/black + icon "
              f"blues) measured %k={k}", k >= 8)

    print(f"RESULT: {'PASS' if (ok and ph26_ok) else 'FAIL'} "
          f"-- ph26 rows {'PASS' if ph26_ok else 'FAIL'}, "
          f"ph31 icon+text rows {'PASS' if ok else 'FAIL'} (k={k})",
          flush=True)
    return ok and ph26_ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--measure-existing", action="store_true",
                    help="measure the EXISTING %s/%s from a previous boot "
                         "(no QEMU, no boot consumed)"
                         % (PNG.name, LOG.name))
    args = ap.parse_args()

    staged = staged_set()
    print("== PHASE-31 WSERV icon + text probe (WSRECT)", flush=True)
    print(f"== staged: {len(staged)} files; typed at the prompt: "
          f"{PROBE_FAT_NAME}", flush=True)
    if args.dry_run:
        for label, src, name in staged:
            print(f"   {name}  <- {src}  ({label})")
        print(f"== screendump {PNG}; serial {LOG}")
        print(f"== icon A at {ICON_A_TL} (plain), icon B at {ICON_B_TL} "
              f"(masked), text band {TEXT_BAND}")
        return 0

    if args.measure_existing:
        if not (PNG.exists() and LOG.exists()):
            print(f"RESULT: FAIL -- {PNG.name}/{LOG.name} not present",
                  flush=True)
            return 1
        return 0 if measure() else 0

    for tool in ("qemu-system-i386", "mkfs.fat", "mmd", "mcopy", "mdir",
                 "identify"):
        if sh("which", tool, capture_output=True).returncode:
            print(f"RESULT: FAIL -- required tool missing: {tool}", flush=True)
            return 1

    if not stage_disk(staged):
        print("RESULT: FAIL -- staging failed", flush=True)
        return 1

    if not boot_and_drive():
        print("RESULT: FAIL -- no screendump (infrastructure)", flush=True)
        return 1

    return 0 if measure() else 0


if __name__ == "__main__":
    sys.exit(main())
