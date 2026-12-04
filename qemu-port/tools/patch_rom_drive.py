#!/usr/bin/env python3
"""Port-only ROM-drive bridge: map genuine Z: resource paths onto local C:.

The x86 port has exactly one local drive: genuine EFILE glue maps local drive
0 to C: and mounts the single FAT32 image there (genuine/efile/efile_glue.cpp,
EfilePortClient).  There is no ROM drive Z:.  Genuine Symbian DLLs nonetheless
hard-code Z:\\ paths for their own resource files, e.g. AVKON.DLL asks for
z:\\resource\\avkon.rsc and CONE.DLL for z:\\Resource\\Apps\\eikpriv.rsc.
Those opens miss, CCoeEnv's loaded-resource array stays empty, and
CCoeEnv::DoResourceFileForIdL() panics the app in CArrayFixBase::At().

This tool rewrites the UTF-16LE drive prefix of those path literals in the
port-built genuine images only (qemu-port/genuine/build).  It changes NO
resource bytes, NO Symbian logic and NO API: it is the x86/PC glue that makes
the genuine Z: paths resolve on the port's single FAT volume.  The prebuilt
EUSER.DLL and kernelhwsrv/ are never touched.

Usage:
    python3 tools/patch_rom_drive.py            # patch, report every change
    python3 tools/patch_rom_drive.py --verify   # fail if any Z: literal remains
"""
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
BUILD = PORT / "genuine" / "build"
SUFFIXES = (".DLL", ".EXE", ".E32", ".FSY")

LOWER = ("z:\\".encode("utf-16-le"), "c:\\".encode("utf-16-le"))
UPPER = ("Z:\\".encode("utf-16-le"), "C:\\".encode("utf-16-le"))


def patch(data: bytes):
    n = 0
    for old, new in (LOWER, UPPER):
        count = data.count(old)
        if count:
            data = data.replace(old, new)
            n += count
    return data, n


def main():
    verify = "--verify" in sys.argv[1:]
    changed = 0
    remaining = 0
    for path in sorted(p for p in BUILD.iterdir()
                       if p.is_file() and p.name.upper().endswith(SUFFIXES)):
        data = path.read_bytes()
        after, n = patch(data)
        if verify:
            left = after.count(LOWER[0]) + after.count(UPPER[0])
            remaining += left
            if left:
                print(f"FAIL {path.name}: {left} Z: literal(s) remain")
            continue
        if n:
            path.write_bytes(after)
            changed += n
            print(f"patched {path.name}: {n} Z: path literal(s) -> C:")
    if verify:
        if remaining:
            print(f"RESULT: FAIL ({remaining} ROM-drive literals remain)")
            return 1
        print("RESULT: PASS (no ROM-drive literals in genuine/build)")
        return 0
    print(f"RESULT: patched {changed} ROM-drive literal(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
