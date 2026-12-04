#!/usr/bin/env python3
"""Read-only provenance verifier for the baked Symbian desktop assets.

Checks, without writing anything:
  1. every x6_* asset in resources/desktop/symbian_assets.idx has a
     SHA-256-pinned source PNG in assets/ref_icons (pins decoded from
     genuine/desktop/tools/make_symbian_assets.py: REF_ICON_SOURCES),
  2. assets/fonts/nokia/s60ssb.ttf (source of font_s60_aa2) matches its
     pin in assets/fonts/nokia/PROVENANCE.md,
  3. the x6_wallpaper / x6_skin_top source PNGs in ../.scratch_x6wall
     match the X6_WALLPAPER_SHA / X6_SKIN_TOP_SHA pins recorded in
     make_symbian_assets.py,
  4. index offsets are contiguous: first offset is 0, every
     offset+size equals the next offset, and the last offset+size
     equals the raw asset file size.

Prints PASS/FAIL per check and a final RESULT line; exits 1 on any FAIL.
"""

import hashlib
import os
import re
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
QEMU_PORT = os.path.dirname(TOOLS_DIR)
PROJECT_ROOT = os.path.dirname(QEMU_PORT)

IDX_PATH = os.path.join(QEMU_PORT, "resources", "desktop", "symbian_assets.idx")
RAW_PATH = os.path.join(QEMU_PORT, "resources", "desktop", "symbian_assets.raw")
GEN_PATH = os.path.join(QEMU_PORT, "genuine", "desktop", "tools",
                        "make_symbian_assets.py")
REF_ICONS_DIR = os.path.join(QEMU_PORT, "assets", "ref_icons")
FONT_PROV_PATH = os.path.join(QEMU_PORT, "assets", "fonts", "nokia",
                              "PROVENANCE.md")
FONT_TTF_PATH = os.path.join(QEMU_PORT, "assets", "fonts", "nokia",
                             "s60ssb.ttf")
SCRATCH_DIR = os.path.join(PROJECT_ROOT, ".scratch_x6wall")

REF_ICON_ENTRY_RE = re.compile(
    r'"(x6_[a-z0-9_]+)":\s*\(\s*"([^"]+)"\s*,\s*'
    r'"([0-9a-fA-F]{64})"\s*\)')
PIN_ASSIGN_RE = re.compile(r'^(X6_[A-Z_]+_SHA)\s*=\s*"([0-9a-fA-F]{64})"',
                           re.MULTILINE)
FONT_PROV_RE = re.compile(r"s60ssb\.ttf\s+([0-9a-fA-F]{64})")
IDX_DATA_RE = re.compile(r"^(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*$")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_generator_pins():
    with open(GEN_PATH, "r", encoding="utf-8") as f:
        text = f.read()
    ref_icons = {name: (fname, sha.lower())
                 for name, fname, sha in REF_ICON_ENTRY_RE.findall(text)}
    assigns = {key: sha.lower() for key, sha in PIN_ASSIGN_RE.findall(text)}
    return ref_icons, assigns


def parse_index():
    entries = []
    with open(IDX_PATH, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            m = IDX_DATA_RE.match(line)
            if not m:
                raise ValueError("unparseable idx line %d: %r"
                                 % (lineno, line))
            name, off, size, w, h = m.groups()
            entries.append((name, int(off), int(size), int(w), int(h)))
    return entries


def main():
    failures = []

    try:
        ref_pins, sha_assigns = load_generator_pins()
        idx_entries = parse_index()
    except (OSError, ValueError) as exc:
        print("FAIL check0 (input parsing): %s" % exc)
        print("RESULT: FAIL")
        return 1

    idx_names = [e[0] for e in idx_entries]
    x6_names = [n for n in idx_names if n.startswith("x6_")]

    # ---- check 1: x6_* ref-icon assets vs pinned ref_icons PNGs ----
    # x6_wallpaper / x6_skin_top live in .scratch_x6wall and are verified
    # against their own pins in check 3, not against ref_icons.
    SCRATCH_PINNED_X6 = ("x6_wallpaper", "x6_skin_top")
    detail1 = []
    ok1 = True
    for name in x6_names:
        if name not in ref_pins:
            if name in SCRATCH_PINNED_X6:
                detail1.append("%s: pinned via check3 (.scratch_x6wall), "
                               "skipped here" % name)
                continue
            ok1 = False
            detail1.append("%s: in idx but no pin in REF_ICON_SOURCES" % name)
            continue
        fname, pinned = ref_pins[name]
        path = os.path.join(REF_ICONS_DIR, fname)
        if not os.path.isfile(path):
            ok1 = False
            detail1.append("%s: source %s missing" % (name, fname))
            continue
        actual = sha256_file(path)
        if actual != pinned:
            ok1 = False
            detail1.append("%s: %s sha256 %s != pinned %s"
                           % (name, fname, actual, pinned))
        else:
            detail1.append("%s <- %s OK" % (name, fname))
    for name in sorted(ref_pins):
        if name not in idx_names:
            ok1 = False
            detail1.append("pin %s (-> %s) has no idx entry"
                           % (name, ref_pins[name][0]))
    status1 = "PASS" if ok1 else "FAIL"
    print("[%s] check1: %d x6_* ref icons vs %d SHA pins in "
          "make_symbian_assets.py" % (status1, len(x6_names), len(ref_pins)))
    for line in detail1:
        print("       " + line)
    if not ok1:
        failures.append("check1")

    # ---- check 2: font_s60_aa2 source s60ssb.ttf vs PROVENANCE.md pin ----
    ok2 = True
    detail2 = []
    prov_pin = None
    if os.path.isfile(FONT_PROV_PATH):
        with open(FONT_PROV_PATH, "r", encoding="utf-8") as f:
            m = FONT_PROV_RE.search(f.read())
        if m:
            prov_pin = m.group(1).lower()
    if prov_pin is None:
        ok2 = False
        detail2.append("no s60ssb.ttf sha256 pin found in %s" % FONT_PROV_PATH)
    elif not os.path.isfile(FONT_TTF_PATH):
        ok2 = False
        detail2.append("source font missing: %s" % FONT_TTF_PATH)
    else:
        actual = sha256_file(FONT_TTF_PATH)
        if actual == prov_pin:
            detail2.append("s60ssb.ttf sha256 %s matches PROVENANCE.md"
                           % actual)
        else:
            ok2 = False
            detail2.append("s60ssb.ttf sha256 %s != pinned %s"
                           % (actual, prov_pin))
    status2 = "PASS" if ok2 else "FAIL"
    print("[%s] check2: font_s60_aa2 source s60ssb.ttf vs "
          "assets/fonts/nokia/PROVENANCE.md" % status2)
    for line in detail2:
        print("       " + line)
    if not ok2:
        failures.append("check2")

    # ---- check 3: x6_wallpaper / x6_skin_top sources vs comment pins ----
    wallpaper_pin = sha_assigns.get("X6_WALLPAPER_SHA")
    skin_pin = sha_assigns.get("X6_SKIN_TOP_SHA")
    wallpaper_src = os.path.join(SCRATCH_DIR, "200250A8.png")
    skin_src = os.path.join(SCRATCH_DIR, "101f84b9_Series60Skin.png")
    ok3 = True
    detail3 = []
    for label, src, pin in (("x6_wallpaper", wallpaper_src, wallpaper_pin),
                            ("x6_skin_top", skin_src, skin_pin)):
        if pin is None:
            ok3 = False
            detail3.append("%s: pin not found in make_symbian_assets.py"
                           % label)
        elif not os.path.isfile(src):
            ok3 = False
            detail3.append("%s: source %s missing" % (label, src))
        else:
            actual = sha256_file(src)
            if actual == pin:
                detail3.append("%s <- %s OK" % (label, src))
            else:
                ok3 = False
                detail3.append("%s: %s sha256 %s != pinned %s"
                               % (label, src, actual, pin))
    status3 = "PASS" if ok3 else "FAIL"
    print("[%s] check3: x6_wallpaper/x6_skin_top sources in .scratch_x6wall "
          "vs make_symbian_assets.py pins" % status3)
    for line in detail3:
        print("       " + line)
    if not ok3:
        failures.append("check3")

    # ---- check 4: index offset contiguity ----
    ok4 = True
    detail4 = []
    if len(idx_names) != len(set(idx_names)):
        ok4 = False
        detail4.append("duplicate asset names in index")
    ordered = sorted(idx_entries, key=lambda e: e[1])
    if ordered[0][1] != 0:
        ok4 = False
        detail4.append("first offset is %d, expected 0" % ordered[0][1])
    for cur, nxt in zip(ordered, ordered[1:]):
        end = cur[1] + cur[2]
        if end != nxt[1]:
            ok4 = False
            detail4.append("%s: offset %d + size %d = %d != next offset %d "
                           "(%s)" % (cur[0], cur[1], cur[2], end, nxt[1],
                                     nxt[0]))
    last_end = ordered[-1][1] + ordered[-1][2]
    if os.path.isfile(RAW_PATH):
        raw_size = os.path.getsize(RAW_PATH)
        if last_end != raw_size:
            ok4 = False
            detail4.append("last end %d != raw file size %d"
                           % (last_end, raw_size))
        else:
            detail4.append("contiguous 0..%d, matches raw size %d (%d assets)"
                           % (last_end, raw_size, len(ordered)))
    else:
        detail4.append("raw file missing, contiguity checked to %d only"
                       % last_end)
    status4 = "PASS" if ok4 else "FAIL"
    print("[%s] check4: index offset contiguity" % status4)
    for line in detail4:
        print("       " + line)
    if not ok4:
        failures.append("check4")

    if failures:
        print("RESULT: FAIL (%s)" % ", ".join(failures))
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
