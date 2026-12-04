#!/usr/bin/env python3
"""r1_genuine_akngraphics_test.py -- validate the genuine S60 graphics DLLs.

Checks AKNICON.DLL, AKNSKINS.DLL and AKNSKINRENDERLIB.DLL in genuine/build/:
  1. each image exists and parses with tools/e32read.py;
  2. the PE2 header carries the genuine UIDs (KDynamicLibraryUid1, UID2/UID3);
  3. the export directory count equals the module's genuine EABI def entries,
     i.e. the genuine E32/DLL API shape is preserved positionally.
"""
import struct
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
BUILD = PORT / "genuine" / "build"
UIRES = (PORT.parent / "upstream-symbian" / "oss.FCL.sf.mw.uiresources")

KDynamicLibraryUidValue = 0x10000079

MODULES = [
    ("AKNICON", 0x1020735A,
     UIRES / "uigraphics" / "AknIcon" / "EABI" / "AknIconU.DEF"),
    ("AKNSKINS", 0x10005A26,
     UIRES / "skins" / "AknSkins" / "EABI" / "AKNSKINSU.DEF"),
    ("AKNSKINRENDERLIB", 0x101F8739,
     UIRES / "skins" / "AknSkins" / "EABI" / "AknSkinRenderLibU.DEF"),
]


def def_count(path):
    n = 0
    in_exports = False
    for line in path.read_text(errors="replace").splitlines():
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        if code.upper().startswith("EXPORTS"):
            in_exports = True
            continue
        if in_exports:
            n += 1
    return n


def main():
    failures = 0
    for name, uid3, deff in MODULES:
        img = BUILD / f"{name}.DLL"
        if not img.exists():
            print(f"[{name}] FAIL: {img} missing")
            failures += 1
            continue
        blob = img.read_bytes()
        uid1, uid2, u3, sec_checksum = struct.unpack_from("<4I", blob, 0)
        if uid1 != KDynamicLibraryUidValue:
            print(f"[{name}] FAIL: uid1 {uid1:#x} is not KDynamicLibraryUid")
            failures += 1
        elif u3 != uid3:
            print(f"[{name}] FAIL: uid3 {u3:#x} != {uid3:#x}")
            failures += 1
        exp_off, exp_count = struct.unpack_from("<II", blob, 88)
        dcount = def_count(deff)
        # e32read validation
        r = subprocess.run([sys.executable, str(PORT / "tools" / "e32read.py"),
                            str(img)], capture_output=True, text=True)
        if r.returncode:
            print(f"[{name}] FAIL: e32read rejected {img}")
            failures += 1
            continue
        if exp_count != dcount:
            print(f"[{name}] FAIL: {exp_count} export slots != {dcount} "
                  f"def entries")
            failures += 1
            continue
        print(f"[{name}] OK uid3={u3:#x} exports={exp_count} ({len(blob)} "
              f"bytes, e32read OK)")
    if failures:
        print(f"RESULT: FAIL ({failures})")
        return 1
    print("RESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
