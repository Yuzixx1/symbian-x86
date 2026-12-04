#!/usr/bin/env python3
"""build_aknpriv_rsc.py -- build the GENUINE AvKon private resource file
AKNPRIV.RSC.

The genuine CAknLibrary::ResourceFileArrayL
(upstream uifw/AvKon/src/aknlib.cpp:60) opens ``z:\\resource\\aknpriv.rsc``
(KAknPrivResourceFile), and the stage audit found that file absent from the
FAT volume.  This script compiles it from the unmodified upstream source

  oss.FCL.sf.mw.classicui/uifw/AvKon/srcdata/AknPriv.rss   (NAME AKPV)

with the tree's proven rcomp flow (the same pipeline as
genuine/eikcoctl/build_eikcoctl_rsc.py and
genuine/avkon/build_akninit_rsc.py): gcc -E pre-pass (rcomp has no
preprocessor of its own), then the genuine host rcomp (-u), which runs the
uidcrc host tool to write the 16-byte UID header.

Include paths reuse, READ-ONLY, the avkon chunk's casefold epoc32-style
include tree (genuine/avkon/inc already resolves <uikon.rh>, <eikon.rh>,
<avkon.hrh>, <AknPriv.rh>, <AknPriv.hrh>, <e32keys.h> and <avkon.loc>)
plus the genuine avkon/uikon imports trees and the genuine loc directory
for <avkon.loc>.

Intermediates live ONLY under genuine/avkon/obj/aknpriv_rsc/; the
deliverable is genuine/build/AKNPRIV.RSC.

Usage (from qemu-port/):
  python3 genuine/avkon/build_aknpriv_rsc.py
"""
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/avkon
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
GENUINE = PORT / "genuine"
OBJ = HERE / "obj" / "aknpriv_rsc"
BUILD = GENUINE / "build"

RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
RSS = UP / "uifw" / "AvKon" / "srcdata" / "AknPriv.rss"
LOC = UP / "classicui_plat" / "avkon_localised_texts_api" / "loc"

# casefold epoc32-style include tree, reused read-only from the avkon chunk
# (it already resolves uikon.rh, eikon.rh, avkon.hrh, aknpriv.rh/hrh,
# e32keys.h and avkon.loc)
INC_GEN = HERE / "inc"
AVKON_IMPORTS_INC = HERE / "imports" / "inc"
UIKON_IMPORTS_INC = PORT / "genuine" / "uikon" / "imports" / "inc"

# UID1 of every compiled .rsc (the fixed resource-file UID rcomp writes);
# UID2 is 0 (AknPriv.rss has no uid2 statement); UID3 is the NAME-derived
# offset value (rcomp.cpp SetIdFromName: base-27 letter encoding), 0x6DFC
# for NAME AKPV, so resource ids are 0x6DFCxxx.
K_RSC_UID1 = 0x101F4A6B
K_AKPV_OFFSET = 0x6DFC

# R_AKNPRIV_DEFAULT_CONSOLE_FONTSPEC_TYPEFACE in the generated .rsg: used to
# verify (a) the NAME AKPV offset really landed in UID3 and (b) a known
# genuine string reached the compiled resource body.
EID_BITS = 0x0FFF
TYPEFACE_ID = 0x6DFC008


def run(*args):
    env = dict(os.environ)
    # the harness LD_LIBRARY_PATH points at an incompatible libstdc++ that
    # breaks both gcc and the host rcomp binary
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True,
                          text=True, env=env)


def main():
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    if not RSS.exists():
        raise SystemExit(f"genuine source missing: {RSS}")
    OBJ.mkdir(parents=True, exist_ok=True)
    pp = OBJ / "aknpriv_pp.rss"
    rsc = OBJ / "aknpriv.rsc"
    rsg = OBJ / "aknpriv.rsg"
    incs = [f"-I{p}" for p in
            (OBJ, INC_GEN, AVKON_IMPORTS_INC, UIKON_IMPORTS_INC, LOC)
            if Path(p).is_dir()]
    r = run("gcc", "-E", "-x", "c", "-P", *incs, str(RSS), "-o", str(pp))
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"[aknpriv] cpp pre-pass failed for {RSS}")
    r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"[aknpriv] rcomp failed for {RSS}")

    data = rsc.read_bytes()
    uid1, uid2, uid3, _crc = struct.unpack_from("<4I", data, 0)
    if uid1 != K_RSC_UID1:
        raise SystemExit(f"[aknpriv] bad uid1 {uid1:#010x}, expected "
                         f"{K_RSC_UID1:#010x}")
    if uid3 != K_AKPV_OFFSET:
        raise SystemExit(f"[aknpriv] bad uid3 {uid3:#010x}, expected "
                         f"{K_AKPV_OFFSET:#010x} (NAME AKPV)")

    # resource table: 2-byte file offset per resource, then the table's own
    # 2-byte offset at end of file (same layout genuine/uiklaf parses)
    table_offset, = struct.unpack_from("<H", data, len(data) - 2)
    n = (len(data) - table_offset - 2) // 2
    entries = struct.unpack_from("<" + "H" * n, data, table_offset)
    index = (TYPEFACE_ID & EID_BITS) - 1
    if not 0 <= index < len(entries):
        raise SystemExit(f"[aknpriv] resource index {index} out of table "
                         f"({len(entries)} entries)")
    start = entries[index]
    end = entries[index + 1] if index + 1 < len(entries) else table_offset
    blob = data[start:end]
    # the genuine TBUF text: rcomp's compressed-unicode mode stores this
    # file's strings as 8-bit chars; accept the UTF-16LE form too so the
    # check survives a non-compressing rcomp
    text = b"System One"
    if text not in blob and \
            text.decode().encode("utf-16-le") not in blob:
        raise SystemExit("[aknpriv] R_AKNPRIV_DEFAULT_CONSOLE_FONTSPEC_"
                         "TYPEFACE text missing from compiled resource")

    out = BUILD / "AKNPRIV.RSC"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"[aknpriv] rcomp {RSS.name} -> {out} ({len(data)} bytes)")
    print(f"[aknpriv] uid1 {uid1:#010x}, uid2 {uid2:#010x}, uid3 "
          f"{uid3:#010x} (NAME AKPV offset); {n} resources; verified "
          f"R_AKNPRIV_DEFAULT_CONSOLE_FONTSPEC_TYPEFACE at index {index}")


if __name__ == "__main__":
    main()
