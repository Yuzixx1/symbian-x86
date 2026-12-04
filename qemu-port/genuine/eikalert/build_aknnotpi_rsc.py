#!/usr/bin/env python3
"""build_aknnotpi_rsc.py -- build the GENUINE AVKON notifier-controller
resource file AKNNOTPI.RSC.

The genuine CAknNotifierController::ConstructL (upstream
uifw/EikStd/srvuisrc/AknNotifierControllerPlugin.cpp:41,125-128) opens
``z:\\resource\\aknnotpi.rsc`` (KRESOURCEFILE) through
BaflUtils::NearestLanguageFile + CCoeEnv::AddResourceFileL, and leaves
KErrNotFound when the file is absent, killing EIKSRVS.EXE one step past the
eiksrvui.rsc stage.  This script compiles it from the unmodified upstream
source

  oss.FCL.sf.mw.classicui/uifw/AknGlobalUI/notpisrc/aknnotpi.rss  (NAME TNFP)

with the tree's proven rcomp flow (the same pipeline as
genuine/avkon/build_aknpriv_rsc.py and genuine/eikcoctl/
build_eikcoctl_rsc.py): gcc -E pre-pass (rcomp has no preprocessor of its
own), then the genuine host rcomp (-u), which runs the uidcrc host tool to
write the 16-byte UID header.

aknnotpi.rss references bitmap ids the staged stub avkon.mbg
(genuine/avkon/imports/inc) does not list (EMbmAvkonQgn_note_keyguard_*);
bitmap bodies live in ROM .mbm files this port does not ship, so those ids
are -D'd to 0 by the same converge loop genuine/avkon's avkon.rss build
(tools/r1_genuine_resources2_test.py compile_one) uses, derived from
rcomp's own "Cannot convert" diagnostics -- no id is invented.

Include paths reuse, READ-ONLY: the avkon chunk's casefold epoc32-style
include tree (genuine/avkon/inc already resolves <eikon.rh>, <eikcore.rsg>,
<avkon.rsg>, <avkon.rh>, <avkon.hrh>, <AiwCommon.rh>, <avkon.mbg>,
<e32keys.h> and <avkon.loc>), the genuine avkon/uikon imports trees, the
genuine loc directory for <avkon.loc>, and the two AknGlobalUI directories
for "AknNotifyPlugin.hrh" (notpiinc) and <aknnotifyplugin.loc> (loc).

Intermediates live ONLY under genuine/eikalert/obj/aknnotpi_rsc/; the
deliverable is genuine/build/AKNNOTPI.RSC.

Usage (from qemu-port/):
  python3 genuine/eikalert/build_aknnotpi_rsc.py
"""
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/eikalert
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
GENUINE = PORT / "genuine"
OBJ = HERE / "obj" / "aknnotpi_rsc"
BUILD = GENUINE / "build"

RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
RSS = UP / "uifw" / "AknGlobalUI" / "notpisrc" / "aknnotpi.rss"
NOTPIINC = UP / "uifw" / "AknGlobalUI" / "notpiinc"
AGLOC = UP / "uifw" / "AknGlobalUI" / "loc"
LOC = UP / "classicui_plat" / "avkon_localised_texts_api" / "loc"

# casefold epoc32-style include tree, reused read-only from the avkon chunk
INC_GEN = PORT / "genuine" / "avkon" / "inc"
AVKON_IMPORTS_INC = PORT / "genuine" / "avkon" / "imports" / "inc"
UIKON_IMPORTS_INC = PORT / "genuine" / "uikon" / "imports" / "inc"

# UID1 of every compiled .rsc (the fixed resource-file UID rcomp writes);
# UID2 is 0 (aknnotpi.rss has no uid2 statement); UID3 is the NAME-derived
# offset value (rcomp.cpp SetIdFromName: base-27 letter encoding), 0x62A4C
# for NAME TNFP, so resource ids are 0x62A4Cxxx.
K_RSC_UID1 = 0x101F4A6B
K_TNFP_OFFSET = 0x62A4C

# R_KEYLOCK_SOFTKEYS_UNLOCK_EMPTY (0x62a4c003 in the generated .rsg, after
# RSS_SIGNATURE 0x62a4c001 and TBUF16 0x62a4c002): used to verify (a) the
# NAME TNFP offset really landed in UID3 and (b) a known genuine
# resource sits at its table index in the compiled body.
EID_BITS = 0x0FFF
KEYLOCK_CBA_ID = 0x62A4C003

# rcomp stops at the first "Cannot convert" fatal error, so the converge
# loop needs one round per unresolved bitmap id (~40 here)
CONVERGE_ROUNDS = 64


def run(*args):
    env = dict(os.environ)
    # the harness LD_LIBRARY_PATH points at an incompatible libstdc++ that
    # breaks both gcc and the host rcomp binary
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True,
                          text=True, env=env)


def compile_rss(incs, defines):
    """cpp -E -P then genuine rcomp, with the -D=0 converge loop for the
    bitmap ids the staged stub avkon.mbg does not list.  Returns
    (rsc_path, rsg_path, log) or (None, None, log)."""
    pp = OBJ / "aknnotpi_pp.rss"
    rsc = OBJ / "aknnotpi.rsc"
    rsg = OBJ / "aknnotpi.rsg"
    log = ""
    for _ in range(CONVERGE_ROUNDS):
        r = run("gcc", "-E", "-x", "c", "-P", *incs, *[d for d in defines],
                str(RSS), "-o", str(pp))
        if r.returncode:
            sys.stderr.write(r.stdout + r.stderr)
            return None, None, "cpp pre-pass failed"
        r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
        # rcomp writes its diagnostics (the "Cannot convert" lines the
        # converge loop feeds on) to stderr
        log = (r.stdout or "") + (r.stderr or "")
        if not r.returncode:
            return rsc, rsg, log
        unknown = []
        for ln in log.splitlines():
            if 'Cannot convert "' in ln and '" to a number' in ln:
                unknown.append(ln.split('Cannot convert "')[1].split('"')[0])
        if not unknown:
            return None, None, log
        for sym in sorted(set(unknown)):
            if f"-D{sym}=0" not in defines:
                defines.append(f"-D{sym}=0")
    return None, None, "rcomp did not converge: " + log.strip().splitlines()[-1]


def main():
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    if not RSS.exists():
        raise SystemExit(f"genuine source missing: {RSS}")
    OBJ.mkdir(parents=True, exist_ok=True)
    incs = [f"-I{p}" for p in
            (OBJ, INC_GEN, AVKON_IMPORTS_INC, UIKON_IMPORTS_INC,
             NOTPIINC, AGLOC, LOC, RSS.parent)
            if Path(p).is_dir()]
    rsc, rsg, log = compile_rss(incs, [])
    if rsc is None:
        sys.stderr.write(log)
        raise SystemExit("[aknnotpi] rcomp failed for " + str(RSS))

    data = rsc.read_bytes()
    uid1, uid2, uid3, _crc = struct.unpack_from("<4I", data, 0)
    if uid1 != K_RSC_UID1:
        raise SystemExit(f"[aknnotpi] bad uid1 {uid1:#010x}, expected "
                         f"{K_RSC_UID1:#010x}")
    if uid3 != K_TNFP_OFFSET:
        raise SystemExit(f"[aknnotpi] bad uid3 {uid3:#010x}, expected "
                         f"{K_TNFP_OFFSET:#010x} (NAME TNFP)")

    # resource table: 2-byte file offset per resource, then the table's own
    # 2-byte offset at end of file (same layout genuine/uiklaf parses)
    table_offset, = struct.unpack_from("<H", data, len(data) - 2)
    n = (len(data) - table_offset - 2) // 2
    entries = struct.unpack_from("<" + "H" * n, data, table_offset)
    index = (KEYLOCK_CBA_ID & EID_BITS) - 1
    if not 0 <= index < len(entries):
        raise SystemExit(f"[aknnotpi] resource index {index} out of table "
                         f"({len(entries)} entries)")
    # the compiled r_keylock_softkeys_unlock_empty body: the CBA resource
    # carries the genuine loc string "Unlock" from <avkon.loc>
    start = entries[index]
    end = entries[index + 1] if index + 1 < len(entries) else table_offset
    blob = data[start:end]
    text = b"Unlock"
    if text not in blob and \
            text.decode().encode("utf-16-le") not in blob:
        raise SystemExit("[aknnotpi] R_KEYLOCK_SOFTKEYS_UNLOCK_EMPTY body "
                         "does not carry the genuine 'Unlock' text")

    out = BUILD / "AKNNOTPI.RSC"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"[aknnotpi] rcomp {RSS.name} -> {out} ({len(data)} bytes)")
    print(f"[aknnotpi] uid1 {uid1:#010x}, uid2 {uid2:#010x}, uid3 "
          f"{uid3:#010x} (NAME TNFP offset); {n} resources; verified "
          f"R_KEYLOCK_SOFTKEYS_UNLOCK_EMPTY at index {index}")


if __name__ == "__main__":
    main()
