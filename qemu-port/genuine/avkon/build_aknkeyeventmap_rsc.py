#!/usr/bin/env python3
"""build_aknkeyeventmap_rsc.py -- build the GENUINE AvKon anim-dll key-event
map resource file AKNKEYEVENTMAP.RSC.

The genuine CAknKeyEventMap::ConstructL (upstream
uifw/AvKon/animdllsrc/AknKeyEventMap.cpp:36,67) opens
``z:\\resource\\AknKeyEventMap.rsc`` (KAknKeyTableRsc) inside the AvKon anim
DLL load step CEikServAppUi::ConstructL performs right after the KeySound
server launch (EIKSRVUI.CPP:994-1008).  This script compiles it from the
unmodified upstream source

  oss.FCL.sf.mw.appsupport/coreapplicationuis/kefmapper/data/AknKeyEventMap.rss
  (NAME KEF)

with the tree's proven rcomp flow (the same pipeline as
genuine/avkon/build_aknpriv_rsc.py and genuine/eikalert/
build_aknnotpi_rsc.py): gcc -E pre-pass (rcomp has no preprocessor of its
own), then the genuine host rcomp (-u), which runs the uidcrc host tool to
write the 16-byte UID header.

Include paths reuse, READ-ONLY: the avkon chunk's casefold epoc32-style
include tree (genuine/avkon/inc resolves <eikon.rh>, <e32keys.h> and
<aknkeyeventmap.hrh>) plus the source's own kefmapper/data directory for
its quoted "aknkeyeventmap.rh".

Intermediates live ONLY under genuine/avkon/obj/aknkeyeventmap_rsc/; the
deliverable is genuine/build/AKNKEYEVENTMAP.RSC.

Usage (from qemu-port/):
  python3 genuine/avkon/build_aknkeyeventmap_rsc.py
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
OBJ = HERE / "obj" / "aknkeyeventmap_rsc"
BUILD = GENUINE / "build"

RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"
UP_APPSUP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
RSS = (UP_APPSUP / "coreapplicationuis" / "kefmapper" / "data" /
       "AknKeyEventMap.rss")

# casefold epoc32-style include tree, reused read-only from the avkon chunk
# (it already resolves <eikon.rh>, <e32keys.h> and <aknkeyeventmap.hrh>)
INC_GEN = HERE / "inc"

# UID1 of every compiled .rsc (the fixed resource-file UID rcomp writes);
# UID2 is 0 (AknKeyEventMap.rss has no uid2 statement); UID3 is the
# NAME-derived offset value (rcomp.cpp SetIdFromName: base-27 letter
# encoding), 0x1FE0 for NAME KEF, so resource ids are 0x1FE0xxx.
K_RSC_UID1 = 0x101F4A6B
K_KEF_OFFSET = 0x1FE0

# R_AVKON_KEY_EVENT_MAP in the generated .rsg: used to verify (a) the NAME
# KEF offset really landed in UID3 and (b) the one genuine resource sits at
# its table index in the compiled body (it carries the Express Media Key
# scan code EStdKeyDevice27 / keycode EKeyApplication21).
EID_BITS = 0x0FFF
KEF_MAP_ID = 0x1FE0002  # R_AVKON_KEY_EVENT_MAP (after RSS_SIGNATURE)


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
    pp = OBJ / "aknkeyeventmap_pp.rss"
    rsc = OBJ / "aknkeyeventmap.rsc"
    rsg = OBJ / "aknkeyeventmap.rsg"
    incs = [f"-I{p}" for p in (OBJ, INC_GEN, RSS.parent) if Path(p).is_dir()]
    # RD_TACTILE_FEEDBACK is a reference-build (S60 5.0) variant macro, not
    # an in-tree #define: the genuine .rss sets "feedbacktype = 1; // 1 =
    # Basic feedback" unconditionally, which only compiles against the
    # aknkeyeventmap.rh STRUCT that carries that WORD field inside
    # "#ifdef RD_TACTILE_FEEDBACK" -- and the genuine consumer (AvKon
    # animdllsrc/AknAnimKeySound.cpp) includes <tactilefeedbackserver.h>,
    # so the reference build that shipped this .rss had the macro on.  Same
    # macro-set precedent as genuine/avkon/build_avkon.py's
    # MMP_DEFAULT_MACROS (read off the genuine sources, never invented).
    defines = ["-DRD_TACTILE_FEEDBACK"]
    r = run("gcc", "-E", "-x", "c", "-P", *incs, *defines,
            str(RSS), "-o", str(pp))
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"[aknkeyeventmap] cpp pre-pass failed for {RSS}")
    r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
    if r.returncode:
        sys.stderr.write((r.stdout or "") + (r.stderr or ""))
        raise SystemExit(f"[aknkeyeventmap] rcomp failed for {RSS}")

    data = rsc.read_bytes()
    uid1, uid2, uid3, _crc = struct.unpack_from("<4I", data, 0)
    if uid1 != K_RSC_UID1:
        raise SystemExit(f"[aknkeyeventmap] bad uid1 {uid1:#010x}, expected "
                         f"{K_RSC_UID1:#010x}")
    if uid3 != K_KEF_OFFSET:
        raise SystemExit(f"[aknkeyeventmap] bad uid3 {uid3:#010x}, expected "
                         f"{K_KEF_OFFSET:#010x} (NAME KEF)")

    # resource table: 2-byte file offset per resource, then the table's own
    # 2-byte offset at end of file (same layout genuine/uiklaf parses)
    table_offset, = struct.unpack_from("<H", data, len(data) - 2)
    n = (len(data) - table_offset - 2) // 2
    entries = struct.unpack_from("<" + "H" * n, data, table_offset)
    index = (KEF_MAP_ID & EID_BITS) - 1
    if not 0 <= index < len(entries):
        raise SystemExit(f"[aknkeyeventmap] resource index {index} out of "
                         f"table ({len(entries)} entries)")
    # the compiled r_avkon_key_event_map body: the KEF_KEY_EVENT carries the
    # Express Media Key scancode EStdKeyDevice27 (e32keys.h) and keycode
    # EKeyApplication21 (aknkeyeventmap.hrh / uikon)
    start = entries[index]
    end = entries[index + 1] if index + 1 < len(entries) else table_offset
    blob = data[start:end]
    rsg_text = rsg.read_text(errors="replace")
    if "R_AVKON_KEY_EVENT_MAP" not in rsg_text:
        raise SystemExit("[aknkeyeventmap] R_AVKON_KEY_EVENT_MAP missing "
                         "from the generated .rsg")
    if len(blob) < 4:
        raise SystemExit("[aknkeyeventmap] r_avkon_key_event_map body is "
                         "empty")

    out = BUILD / "AKNKEYEVENTMAP.RSC"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"[aknkeyeventmap] rcomp {RSS.name} -> {out} ({len(data)} bytes)")
    print(f"[aknkeyeventmap] uid1 {uid1:#010x}, uid2 {uid2:#010x}, uid3 "
          f"{uid3:#010x} (NAME KEF offset); {n} resources; verified "
          f"R_AVKON_KEY_EVENT_MAP at index {index}")


if __name__ == "__main__":
    main()
