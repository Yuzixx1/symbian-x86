#!/usr/bin/env python3
"""build_eikcoctl_rsc.py -- build the GENUINE CoCtl resource file
EIKCOCTL.RSC.

The genuine CEikCoCtlLibrary resource list expects
``z:\\System\\Data\\eikcoctl.rsc`` (LafEnv::CoctlResourceFile(), upstream
uiklaf/src/lafenv.cpp:632), and the stage audit found that file absent from
the FAT volume.  This script compiles it from the unmodified upstream source

  oss.FCL.sf.mw.classicui/uifw/uiklaf/resource/EIKCOCTL.RSS   (NAME ECOC)

with the tree's proven rcomp flow (the same pipeline as
genuine/uiklaf/build_uiklaf.py compile_rss and
genuine/avkon/build_akninit_rsc.py): gcc -E pre-pass (rcomp has no
preprocessor of its own), then the genuine host rcomp (-u), which runs the
uidcrc host tool to write the 16-byte UID header.

Include paths reuse, READ-ONLY, the avkon chunk's casefold epoc32-style
include tree (genuine/avkon/inc already resolves <uikon.rh>, <eikon.rh> and
<avkon.loc>) plus the genuine avkon/uikon imports trees, the genuine loc
directory for <avkon.loc>, and the upstream uiklaf resource directory for
"eiktxted.ra" (same directory the genuine reference build compiles
EIKCOCTL.RSS from).

Intermediates live ONLY under genuine/eikcoctl/obj/; the deliverable is
genuine/build/EIKCOCTL.RSC.

Usage (from qemu-port/):
  python3 genuine/eikcoctl/build_eikcoctl_rsc.py
"""
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/eikcoctl
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
GENUINE = PORT / "genuine"
OBJ = HERE / "obj"
BUILD = GENUINE / "build"

RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
RSS = UP / "uifw" / "uiklaf" / "resource" / "EIKCOCTL.RSS"
UIKLAF_RESOURCE = UP / "uifw" / "uiklaf" / "resource"   # "eiktxted.ra"
LOC = UP / "classicui_plat" / "avkon_localised_texts_api" / "loc"

# casefold epoc32-style include tree, reused read-only from the avkon chunk
# (it already resolves uikon.rh, eikon.rh and avkon.loc)
INC_GEN = PORT / "genuine" / "avkon" / "inc"
AVKON_IMPORTS_INC = PORT / "genuine" / "avkon" / "imports" / "inc"
UIKON_IMPORTS_INC = PORT / "genuine" / "uikon" / "imports" / "inc"

# UID1 of every compiled .rsc (the fixed resource-file UID rcomp writes);
# UID2 is 0 (EIKCOCTL.RSS has no uid2 statement); UID3 is the NAME-derived
# offset value, 0x18a92 for NAME ECOC, so resource ids are 0x18a92xxx.
K_RSC_UID1 = 0x101F4A6B
K_ECOC_OFFSET = 0x18A92

# R_EIK_TBUF_MAX_CHARACTERS_REACHED in the generated .rsg: used to verify
# (a) the NAME ECOC offset really landed in UID3 and (b) a known genuine
# string reached the compiled resource body.
EID_BITS = 0x0FFF
MAX_CHARS_ID = 0x18A9201E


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
    pp = OBJ / "eikcoctl_pp.rss"
    rsc = OBJ / "eikcoctl.rsc"
    rsg = OBJ / "eikcoctl.rsg"
    incs = [f"-I{p}" for p in
            (OBJ, INC_GEN, AVKON_IMPORTS_INC, UIKON_IMPORTS_INC, LOC,
             UIKLAF_RESOURCE)
            if Path(p).is_dir()]
    r = run("gcc", "-E", "-x", "c", "-P", *incs, str(RSS), "-o", str(pp))
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"[eikcoctl] cpp pre-pass failed for {RSS}")
    r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"[eikcoctl] rcomp failed for {RSS}")

    data = rsc.read_bytes()
    uid1, uid2, uid3, _crc = struct.unpack_from("<4I", data, 0)
    if uid1 != K_RSC_UID1:
        raise SystemExit(f"[eikcoctl] bad uid1 {uid1:#010x}, expected "
                         f"{K_RSC_UID1:#010x}")
    if uid3 != K_ECOC_OFFSET:
        raise SystemExit(f"[eikcoctl] bad uid3 {uid3:#010x}, expected "
                         f"{K_ECOC_OFFSET:#010x} (NAME ECOC)")

    # resource table: 2-byte file offset per resource, then the table's own
    # 2-byte offset at end of file (same layout genuine/uiklaf parses)
    table_offset, = struct.unpack_from("<H", data, len(data) - 2)
    n = (len(data) - table_offset - 2) // 2
    entries = struct.unpack_from("<" + "H" * n, data, table_offset)
    index = (MAX_CHARS_ID & EID_BITS) - 1
    if not 0 <= index < len(entries):
        raise SystemExit(f"[eikcoctl] resource index {index} out of table "
                          f"({len(entries)} entries)")
    start = entries[index]
    end = entries[index + 1] if index + 1 < len(entries) else table_offset
    blob = data[start:end]
    # the genuine TBUF text: rcomp's compressed-unicode mode stores this
    # file's strings as 8-bit chars; accept the UTF-16LE form too so the
    # check survives a non-compressing rcomp
    text = b"Maximum number of characters reached"
    if text not in blob and \
            text.decode().encode("utf-16-le") not in blob:
        raise SystemExit("[eikcoctl] R_EIK_TBUF_MAX_CHARACTERS_REACHED text "
                         "missing from compiled resource")

    out = BUILD / "EIKCOCTL.RSC"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"[eikcoctl] rcomp {RSS.name} -> {out} ({len(data)} bytes)")
    print(f"[eikcoctl] uid1 {uid1:#010x}, uid2 {uid2:#010x}, uid3 "
          f"{uid3:#010x} (NAME ECOC offset); {n} resources; verified "
          f"R_EIK_TBUF_MAX_CHARACTERS_REACHED at index {index}")


if __name__ == "__main__":
    main()
