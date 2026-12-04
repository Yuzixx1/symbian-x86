#!/usr/bin/env python3
"""build_uiklaf.py -- compile the GENUINE UIKLAF resource files into .rsc/.rsg.

Sources are the unmodified files in the read-only upstream tree
upstream-symbian/oss.FCL.sf.mw.classicui/uifw/uiklaf/resource (never written):

  EIKCORE.RSS   NAME EIK   -> obj/eikcore.rsc + obj/eikcore.rsg
  EIKPRIV.RSS   NAME EIPV   -> obj/eikpriv.rsc  + obj/eikpriv.rsg
                   (includes <eikcore.rsg>, so EIKCORE compiles first)

This is the resource-only layer of the UIKON/laflaf chunk: the same .rss
files the reference build's EIKCORE.ERK/EIKPRIV.ERK come from.  The
pipeline is the proven rcomp flow of genuine/avkon/build_avkon.py's
generate_rsg(): gcc -E pre-pass (rcomp has no preprocessor of its own),
then the host rcomp built by tools/r1_genuine_rcomp_test.py, which itself
runs the uidcrc host tool to write the 16-byte UID header.

Include paths reuse the avkon chunk's casefold epoc32-style include tree
(genuine/avkon/inc, genuine/avkon/imports/inc, genuine/uikon/imports/inc)
READ-ONLY, plus avkon_localised_texts_api/loc for <avkon.loc>.  This
chunk's own obj/ comes first on the path so <eikcore.rsg> resolves to the
eikcore.rsg just generated here, not to a stale tree copy.

Usage (from qemu-port/):
  python3 genuine/uiklaf/build_uiklaf.py
"""
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/uiklaf
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
from mke32 import uid_checksum                  # noqa: E402
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"

RESOURCE = UP / "uifw" / "uiklaf" / "resource"
RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"
OBJ = HERE / "obj"

# casefold epoc32-style include tree, reused read-only from the avkon chunk
# (it already resolves fontids.hrh, uikon.rh, gulfont.hrh, gulftflg.hrh,
# avkon.hrh and avkon.loc)
INC_GEN = PORT / "genuine" / "avkon" / "inc"
AVKON_IMPORTS_INC = PORT / "genuine" / "avkon" / "imports" / "inc"
UIKON_IMPORTS_INC = PORT / "genuine" / "uikon" / "imports" / "inc"
LOC = UP / "classicui_plat" / "avkon_localised_texts_api" / "loc"

# EIKPRIV.RSS's __WINS__ branch is left undefined: this port targets the
# device (hardware) timeout values, matching the reference build's
# non-WINS variant and the rest of the qemu-port genuine chunks.

# resource id -> offset-table index: RResourceFileImpl::AllocReadLC does
#   resourceIndex = (aResourceId & EIdBits) - 1    (EIdBits = 0x0fff)
# and the high 20 bits are the file's offset value, derived by rcomp from
# the NAME (CurrentId = <NAME id> << 12) and stored as UID3.
EID_BITS = 0x0FFF
NUDGE_CHARS_ID = 0xF3B065               # R_EIK_TBUF_NUDGE_CHARS


def run(*args):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True,
                          text=True, env=env)


import os  # noqa: E402  (after run() is defined for readability)


def compile_rss(rss, stem):
    """gcc -E pre-pass, then rcomp.  Returns the (rsc, rsg) paths."""
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    pp = OBJ / f"{stem}_pp.rss"
    rsc = OBJ / f"{stem}.rsc"
    rsg = OBJ / f"{stem}.rsg"
    incs = [f"-I{p}" for p in
            (OBJ, INC_GEN, AVKON_IMPORTS_INC, UIKON_IMPORTS_INC, LOC)
            if Path(p).is_dir()]
    r = run("gcc", "-E", "-x", "c", "-P", *incs, rss, "-o", pp)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"[uiklaf] cpp pre-pass failed for {rss}")
    r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"[uiklaf] rcomp failed for {rss}")
    return rsc, rsg


def parse_rsc(path):
    """Return (uids[4], num_resources, index_entries) from a rcomp .rsc.

    File layout (uidcrc + rcomp's WriteResourceFile):
      16 bytes  UID1 UID2 UID3 uid-CRC (LE words)
      1 byte    flags
      2 bytes   size of largest resource, uncompressed
      ceil(n/8) bytes  compressed-unicode bit array
      ... resources ...
      table     2-byte file offset per resource, then the table's own
                2-byte offset
    """
    data = path.read_bytes()
    uids = struct.unpack_from("<4I", data, 0)
    flags = data[16]
    table_offset, = struct.unpack_from("<H", data, len(data) - 2)
    n = (len(data) - table_offset - 2) // 2
    entries = struct.unpack_from("<" + "H" * n, data, table_offset)
    return data, uids, flags, entries


def verify_nudge_chars(data, entries):
    """Verify R_EIK_TBUF_NUDGE_CHARS (0xf3b065) is present in eikcore.rsc:
    (a) the offset-value bits (0xf3b) name this file's resource space and
        index 0x065-1 exists in the table;
    (b) that resource carries the 'm.' LBUF text.
    """
    index = (NUDGE_CHARS_ID & EID_BITS) - 1
    assert 0 <= index < len(entries), f"index {index} out of table"
    # the resource: LBUF inside a TBUF2 struct -- the text 'm.' is the last
    # byte pair; scan the resource blob for it
    start = entries[index]
    end = entries[index + 1] if index + 1 < len(entries) else len(data)
    blob = data[start:end]
    found = b"m." in blob
    return index, start, blob, found


def main():
    OBJ.mkdir(parents=True, exist_ok=True)

    # EIKCORE first: EIKPRIV.RSS includes <eikcore.rsg>
    core_rsc, core_rsg = compile_rss(RESOURCE / "EIKCORE.RSS", "eikcore")
    print(f"[uiklaf] EIKCORE.RSS -> {core_rsc} "
          f"({core_rsc.stat().st_size} bytes), {core_rsg} "
          f"({core_rsg.stat().st_size} bytes)")
    priv_rsc, priv_rsg = compile_rss(RESOURCE / "EIKPRIV.RSS", "eikpriv")
    print(f"[uiklaf] EIKPRIV.RSS -> {priv_rsc} "
          f"({priv_rsc.stat().st_size} bytes), {priv_rsg} "
          f"({priv_rsg.stat().st_size} bytes)")

    # UID headers: UID1 is the fixed resource-file UID (0x101f4a6b); UID2 is
    # 0 (neither .rss has a uid2 statement); UID3 is the NAME-derived offset
    # value rcomp passes to uidcrc (CurrentId >> 12).  The stored CRC is
    # re-verified with the port's own uid_checksum.
    for rsc, expect_uid3 in ((core_rsc, 0xF3B), (priv_rsc, 0x19BD6)):
        data, uids, flags, entries = parse_rsc(rsc)
        crc = uid_checksum(*uids[:3])
        print(f"[uiklaf] {rsc.name}: UID1={uids[0]:#010x} "
              f"UID2={uids[1]:#010x} UID3={uids[2]:#010x} "
              f"crc={uids[3]:#010x} (recomputed {crc:#010x}) "
              f"flags={flags:#04x} resources={len(entries)}")
        assert uids[0] == 0x101F4A6B, f"unexpected UID1 {uids[0]:#x}"
        assert uids[2] == expect_uid3, \
            f"unexpected UID3 {uids[2]:#x} (expected {expect_uid3:#x})"
        assert crc == uids[3], f"uid crc mismatch for {rsc}"
        # every resource id generated alongside this .rsc must live in the
        # file's own offset-value space (high 20 bits == UID3)
        rsg = rsc.with_suffix(".rsg")
        for value in (int(m, 16) for m in
                      re.findall(r"0x[0-9a-f]+", rsg.read_text())):
            assert (value >> 12) == expect_uid3, \
                f"{rsg.name}: id {value:#x} outside offset value {expect_uid3:#x}"

    # 0xf3b065 (R_EIK_TBUF_NUDGE_CHARS) present in eikcore.rsc
    data, uids, flags, entries = parse_rsc(core_rsc)
    index, start, blob, found = verify_nudge_chars(data, entries)
    rsg_line = [l for l in core_rsg.read_text().splitlines()
                if "R_EIK_TBUF_NUDGE_CHARS" in l]
    print(f"[uiklaf] verify 0xf3b065: {rsg_line[0].strip() if rsg_line else 'MISSING'}")
    print(f"[uiklaf] verify 0xf3b065: offset-table index {index} "
          f"-> file offset {start:#06x}, {len(blob)} bytes, "
          f"contains 'm.' text: {found}")
    if not rsg_line or f"0x{NUDGE_CHARS_ID:x}" not in rsg_line[0]:
        raise SystemExit("[uiklaf] R_EIK_TBUF_NUDGE_CHARS not found in "
                         "eikcore.rsg")
    if not found:
        raise SystemExit("[uiklaf] 'm.' text resource not found at index "
                         f"{index} of eikcore.rsc")

    # content spot-checks: known EIKCORE strings and the EIKPRIV FEP default
    # (implementation UID string) and system-default view UID
    for path, needles in (
            (core_rsc, (b"Esc", b"Enter", b"Not enough memory",
                        b"Display may be temporarily incomplete")),
            (priv_rsc, (b"::101FD65A", b"System One"))):
        data = path.read_bytes()
        missing = [n for n in needles if n not in data]
        assert not missing, f"{path.name}: missing {missing}"
        print(f"[uiklaf] content spot-check {path.name}: "
              f"{len(needles)} string(s) present")
    assert struct.pack("<I", 0x20022F35) in priv_rsc.read_bytes(), \
        "r_eik_system_default_view_id appuid missing"
    print("[uiklaf] content spot-check eikpriv.rsc: "
          "0x20022F35 view uid present")

    # cross-check the generated .rsg against the reference copies committed
    # in the upstream tree (commonuisupport/uilaf/resource).  The OSS rcomp
    # emits the #define lines only; the reference copies carry extra
    # doxygen "Resource type" comments from a later Nokia rcomp variant, so
    # compare the #define lines, which are all a consumer reads.
    for rsg, reference in ((core_rsg, UP / "commonuisupport" / "uilaf" /
                            "resource" / "EIKCORE.rsg"),
                           (priv_rsg, UP / "commonuisupport" / "uilaf" /
                            "resource" / "EIKPRIV.rsg")):
        if reference.exists():
            defines = [l.rstrip() for l in rsg.read_text().splitlines()
                       if l.startswith("#define")]
            ref_defines = [l.rstrip() for l in
                           reference.read_text(errors="replace").splitlines()
                           if l.startswith("#define")]
            same = defines == ref_defines
            print(f"[uiklaf] {rsg.name} vs upstream reference "
                  f"{reference.name}: {len(defines)} define(s), "
                  f"{'IDENTICAL' if same else 'DIFFERS'}")
            if not same:
                raise SystemExit(f"[uiklaf] {rsg.name} defines differ from "
                                 f"the upstream reference")

    print(f"OK {core_rsc} ({core_rsc.stat().st_size} bytes), "
          f"{priv_rsc} ({priv_rsc.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
