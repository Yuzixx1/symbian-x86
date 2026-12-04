#!/usr/bin/env python3
"""build_aknicon.py -- build the GENUINE AKNICON.DLL as a PE2 E32 image.

Sources are the unmodified files named by
upstream-symbian/oss.FCL.sf.mw.uiresources/uigraphics/AknIcon/group/AknIcon.mmp
(src/ + srvsrc/), compiled through the proven genuine-source pipeline
(aplist/build_aplist.py engine, tools/genuine_build.py flags).  Gaps that no
resident genuine image provides yet are local zero-returning link stubs,
generated into obj/aknicon_stubs.S and recorded in obj/aknicon_stubs.json.
"""
import sys
import argparse
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent.parent      # qemu-port
sys.path.insert(0, str(PORT / "genuine" / "aplist"))

import build_aplist as base           # noqa: E402  (the shared engine)

REPO = PORT.parent
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
AKNICON_SRC = UIRES / "uigraphics" / "AknIcon" / "src"
AKNICON_SRV = UIRES / "uigraphics" / "AknIcon" / "srvsrc"
AKNICON_DEF = UIRES / "uigraphics" / "AknIcon" / "EABI" / "AknIconU.DEF"
HERE = PORT / "genuine" / "akngraphics"
AVKON_INC = PORT / "genuine" / "avkon" / "inc"
PREFIX = HERE / "imports" / "inc" / "akngraphics_prefix.h"
AVKON_INC = PORT / "genuine" / "avkon" / "inc"
PREFIX = HERE / "imports" / "inc" / "akngraphics_prefix.h"

# Everything the module owns lives under genuine/akngraphics/; the shared
# engine's globals are pointed there so no other chunk's files are touched.
HERE = PORT / "genuine" / "akngraphics"
base.OBJ = HERE / "obj"
base.OUT = PORT / "genuine" / "build"
base.IMPORTS = HERE / "imports"

SOURCES = [
    "src/AknBitmap.cpp",
    "src/AknIconManager.cpp",
    "src/AknSourceBitmapIconManager.cpp",
    "src/AknFileProviderIconManager.cpp",
    "src/AknIconFormatHandler.cpp",
    "src/AknIconLoader.cpp",
    "src/AknIconUtils.cpp",
    "src/akniconconfig.cpp",
    "srvsrc/AknIconSrvClient.cpp",
    "srvsrc/AknIconSrvTlsData.cpp",
    "srvsrc/AknIconSrvIconItem.cpp",
    "srvsrc/AknIconSrvSession.cpp",
    "srvsrc/AknIconSrv.cpp",
    "srvsrc/AknIconSrvScheduler.cpp",
    "srvsrc/AknIconSrvCache.cpp",
    "srvsrc/AknIconSrvDebug.cpp",
    "srvsrc/AknIconDataItem.cpp",
    "srvsrc/AknIconDataPreserver.cpp",
    "srvsrc/AknIconSrvUtils.cpp",
    "srvsrc/AknIconSrvPrecacher.cpp",
]


def build(compile_only=False):
    mod = {
        "kind": "dll",
        "uid2": 0x1000008D,
        "uid3": 0x1020735A,
        "def": AKNICON_DEF,
        "srcpath": UIRES / "uigraphics" / "AknIcon",
        "sources": SOURCES,
        "incs": [HERE / "geninc", AKNICON_SRC, AKNICON_SRV,
                 UIRES / "uigraphics" / "AknIcon" / "inc",
                 UIRES / "uigraphics" / "AknIcon" / "srvinc",
                 PORT / "genuine" / "avkon" / "inc",
                 REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
                 "loggingservices" / "filelogger" / "INC"],
        "extra_flags": ["-frtti", "-std=gnu++98", "-fpermissive",
                        "-include", str(PREFIX)],
    }
    return base.build_module("aknicon", mod, compile_only=compile_only)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()
    out = build(compile_only=args.compile_only)
    if out:
        r = base.run(sys.executable, PORT / "tools" / "e32read.py", out,
                     "--quiet")
        if r.returncode:
            raise SystemExit(f"[aknicon] e32read rejected {out}")
        print(f"[aknicon] e32read OK: {out}")


if __name__ == "__main__":
    main()
