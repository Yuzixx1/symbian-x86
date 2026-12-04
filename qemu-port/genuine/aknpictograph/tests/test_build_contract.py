#!/usr/bin/env python3
"""test_build_contract.py -- build contract for genuine AKNPICTOGRAPH.DLL.

Narrow on purpose: it asserts the invariants that make this image *genuine*
rather than merely well-formed, and nothing else.

  1. genuine/aknpictograph/build_aknpictograph.py builds clean and
     tools/e32read.py accepts the result.
  2. E32 header identity: UID1 KDynamicLibraryUidValue, UID2 0x1000008D,
     UID3 0x10207364 (both from group/AknPictograph.mmp), matching UID
     checksum, valid header CRC, KImageDll, x86, EPOC signature.
  3. Export table: exactly the ONE entry of EABI/AknPictographU.DEF, ordinal 1,
     and the target is the *compiled function* CAknPictographInterface::NewL --
     the ELF symbol must be a FUNC in .text at exactly that code offset.  No
     stub, no trap, no synthesized slot may appear here.
  4. Import blocks: exactly two PE2 blocks, EUSER then FEATMGR, each naming
     its resident provider image (pe2_dll_name spelling) and each block's IAT
     words at textSize exactly the ordinals the genuine .def gives those
     symbols, in order.  An ordinal marked ABSENT in the def may not be
     imported.
  5. Ordinal provenance: the staged prebuilt qemu-port/EUSER.DLL exposes
     exactly as many ordinals as bx86gcc/euseru.def declares (2503), which is
     what makes ordinal binding authoritative rather than guessed.
  6. The documented FEATMGR fallback is now genuinely bound: the three
     FeatureManager imports are a real PE2 block naming FEATMGR.DLL (ordinals
     1/2/3 from featmgru.def), obj/aknpictograph_stubs.json is empty, and
     none of them is exported.

Usage (from qemu-port/):
  python3 genuine/aknpictograph/tests/test_build_contract.py
Exit 0 = PASS.
"""
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # genuine/aknpictograph/tests
CHUNK = HERE.parent                             # genuine/aknpictograph
PORT = CHUNK.parent.parent                      # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
PICTO = (REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources" /
         "pictographs" / "AknPictograph")

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb                                   # noqa: E402
from elf2e32 import pe2_dll_name                             # noqa: E402
from mke32 import (crc32_symbian, uid_checksum,              # noqa: E402
                   KImageCrcInitialiser, KDynamicLibraryUidValue)

IMAGE = PORT / "genuine" / "build" / "AKNPICTOGRAPH.DLL"
ELF = CHUNK / "obj" / "aknpictograph.elf"
DEF = PICTO / "EABI" / "AknPictographU.DEF"
EUSER_DEF = EKA / "bx86gcc" / "euseru.def"
EUSER_IMAGE = PORT / "EUSER.DLL"

CODE_BASE = 0x400000
UID2, UID3 = 0x1000008D, 0x10207364          # group/AknPictograph.mmp
NEWL = ("_ZN23CAknPictographInterface4NewLER11CCoeControlR30"
        "MAknPictographAnimatorCallBack")

# The whole genuine EUSER surface this image uses, by symbol name.  The build
# derives the ordinals from euseru.def; the test re-derives them independently
# and requires the image to agree.
EXPECTED_EUSER = [
    "_ZN12CleanupStack3PopEv",                     # CleanupStack::Pop()
    "_ZN12CleanupStack5PushLEP5CBase",             # CleanupStack::PushL(CBase*)
    "_ZN4User12LeaveIfErrorEi",                    # User::LeaveIfError
    "_ZN4User4FreeEPv",                            # User::Free (port delete)
    "_ZN4User7AllocZLEi",                          # User::AllocZL (new(ELeave))
    "_ZN5CBase10Extension_EjRPvS0_",               # CBase::Extension_
    "_ZN5CBaseD2Ev",                               # CBase::~CBase
    "_ZN8RLibrary4LoadERK7TDesC16S2_",             # RLibrary::Load
    "_ZN8RLibrary5CloseEv",                        # RLibrary::Close
    "_ZNK8RLibrary6LookupEi",                      # RLibrary::Lookup
]

# The three FeatureManager imports the genuine source makes.  With a genuine
# FEATMGR.DLL resident in genuine/build/ they are bound as real PE2 imports
# (ordinals 1/2/3 from featmgru.def) instead of zero-returning port stubs, so
# obj/aknpictograph_stubs.json is now empty.  They are NOT exports.
EXPECTED_FEATMGR = [
    "_ZN14FeatureManager14InitializeLibLEv",
    "_ZN14FeatureManager15UnInitializeLibEv",
    "_ZN14FeatureManager16FeatureSupportedEi",
]

failures = []


def check(cond, what, detail=""):
    if cond:
        print(f"  ok   {what}")
    else:
        print(f"  FAIL {what}{': ' + detail if detail else ''}")
        failures.append(what)


def rd(blob, off):
    return struct.unpack_from("<I", blob, off)[0]


def rd_signed(blob, off):
    return struct.unpack_from("<i", blob, off)[0]


def def_table(path):
    """ordinal -> name, and the set of ordinals the def marks ABSENT."""
    names, absent = {}, set()
    for line in Path(path).read_text(errors="replace").splitlines():
        code = line.split(";", 1)[0]
        if not code.strip() or code.strip().upper().startswith("EXPORTS"):
            continue
        marked = "ABSENT" in code
        try:
            entries = gb.parse_def_text("EXPORTS\n\t" + code.strip() + "\n",
                                        str(path))
        except ValueError:
            continue
        for ordinal, name in entries:
            names[ordinal] = name
            if marked:
                absent.add(ordinal)
    return names, absent


def elf_funcs(blob):
    """name -> (value, section index, is FUNC) for defined symbols."""
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
                for i in range(shnum)]
    out = {}
    for sec in sections:
        if sec[1] != 2:                        # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:
                       sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, info, _, shndx = \
                struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                               "replace")
            if name and shndx:
                out[name] = (value, shndx, info & 0xF == 2)
    return out, sections


def main():
    print("== build ==")
    r = subprocess.run([sys.executable, str(CHUNK / "build_aknpictograph.py")],
                       cwd=str(PORT), capture_output=True, text=True)
    check(r.returncode == 0, "build_aknpictograph.py exits 0",
          (r.stdout + r.stderr).strip().splitlines()[-1] if r.returncode else "")
    if failures:
        return finish()
    stub_note = [ln for ln in r.stdout.splitlines() if "stub " in ln]
    check(len(stub_note) == 0,
          "build reports no port stubs (the three FeatureManager imports "
          "are now genuine FEATMGR bindings)",
          str(stub_note))

    r = subprocess.run([sys.executable, str(TOOLS / "e32read.py"),
                        str(IMAGE), "--quiet"], capture_output=True, text=True)
    check(r.returncode == 0, "tools/e32read.py validates the image",
          (r.stdout + r.stderr).strip())
    if not IMAGE.exists():
        check(False, "image exists", str(IMAGE))
        return finish()

    blob = IMAGE.read_bytes()
    code_off = rd(blob, 100)

    print("== E32 header identity ==")
    check(rd(blob, 0) == KDynamicLibraryUidValue, "UID1 is KDynamicLibraryUidValue",
          hex(rd(blob, 0)))
    check(rd(blob, 4) == UID2, f"UID2 is the MMP's {UID2:#010x}", hex(rd(blob, 4)))
    check(rd(blob, 8) == UID3, f"UID3 is the MMP's {UID3:#010x}", hex(rd(blob, 8)))
    check(rd(blob, 12) == uid_checksum(KDynamicLibraryUidValue, UID2, UID3),
          "UID checksum matches")
    hdr = bytearray(blob[:code_off])
    struct.pack_into("<I", hdr, 20, KImageCrcInitialiser)
    check(rd(blob, 20) == crc32_symbian(bytes(hdr)), "header CRC matches")
    check(rd(blob, 44) & 1 == 1, "KImageDll flag set")
    check(struct.unpack_from("<H", blob, 122)[0] == 0x1000, "CPU is x86")
    check(rd(blob, 16) == 0x434F5045, "EPOC signature")

    print("== export table ==")
    def_entries = gb.parse_def(DEF)
    check(len(def_entries) == 1, "the genuine .def declares one export",
          str(def_entries))
    check(def_entries == [(1, NEWL)], "the .def's single entry is NewL @ 1",
          str(def_entries))
    exp_off, exp_count = rd(blob, 88), rd(blob, 92)
    check(exp_count == 1, "export directory holds exactly one ordinal",
          str(exp_count))
    text_size = rd(blob, 96)
    target = rd(blob, exp_off)
    check(exp_off >= code_off and exp_off + 4 <= code_off + rd(blob, 48),
          "export directory lies inside the code region")
    check(target < text_size, f"export target {target:#x} is inside .text",
          hex(target))

    funcs, sections = elf_funcs(ELF.read_bytes())
    check(NEWL in funcs, "NewL symbol present in the linked ELF")
    value, shndx, is_func = funcs.get(NEWL, (0, 0, False))
    check(is_func, "NewL is a FUNC symbol, not an object/stub")
    check(value - CODE_BASE == target,
          "export target is exactly the compiled NewL",
          f"elf {value - CODE_BASE:#x} vs image {target:#x}")

    print("== import blocks ==")
    imp_off = rd(blob, 108)
    blocks_n = rd(blob, 84)
    check(blocks_n == 2, "two PE2 import blocks (EUSER then FEATMGR)",
          str(blocks_n))
    size, = struct.unpack_from("<I", blob, imp_off)
    section_end = imp_off + 4 + size
    blocks_end = 4 + 8 * blocks_n

    def walk_block(b):
        """(provider name bytes, import count) for import-block index b."""
        blk = imp_off + 4 + 8 * b
        name_off, count = struct.unpack_from("<Ii", blob, blk)
        check(name_off >= blocks_end and imp_off + name_off < section_end,
              f"block {b} provider name inside import section")
        name = blob[imp_off + name_off:section_end].split(b"\0", 1)[0]
        return name, count

    # Block 0: EUSER (the prebuilt resident image, bound without a residency
    # check).  IAT words for its slots start at code_off + text_size.
    euser_name, euser_count = walk_block(0)
    expect_name = pe2_dll_name("euser").split(b"\0", 1)[0]
    check(euser_name == expect_name,
          "block 0 names the resident EUSER image",
          f"{euser_name!r} != {expect_name!r}")
    check(euser_count == len(EXPECTED_EUSER),
          f"{len(EXPECTED_EUSER)} EUSER import slots", str(euser_count))

    euser_names, euser_absent = def_table(EUSER_DEF)
    by_name = {n: o for o, n in euser_names.items()}
    expected_ords = []
    for sym in EXPECTED_EUSER:
        check(sym in by_name, f"{sym} is in the genuine euseru.def")
        ordinal = by_name.get(sym, 0)
        check(ordinal not in euser_absent,
              f"{sym} is not ABSENT in euseru.def", f"ordinal {ordinal}")
        expected_ords.append(ordinal)
    iat = [rd(blob, code_off + text_size + 4 * k) for k in range(euser_count)]
    check(iat == expected_ords, "EUSER IAT ordinals match the genuine def, in order",
          f"{iat} != {expected_ords}")

    # Block 1: FEATMGR (genuine imports now that FEATMGR.DLL is resident).
    # IAT words continue right after EUSER's slots.
    feat_name, feat_count = walk_block(1)
    expect_feat = pe2_dll_name("featmgr").split(b"\0", 1)[0]
    check(feat_name == expect_feat,
          "block 1 names the resident FEATMGR image",
          f"{feat_name!r} != {expect_feat!r}")
    check(feat_count == len(EXPECTED_FEATMGR),
          f"{len(EXPECTED_FEATMGR)} FEATMGR import slots", str(feat_count))

    featmgr_names, featmgr_absent = def_table(
        REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
        "featuremgmt" / "featuremgr" / "eabi" / "featmgru.def")
    feat_by_name = {n: o for o, n in featmgr_names.items()}
    feat_ords = []
    for sym in EXPECTED_FEATMGR:
        check(sym in feat_by_name,
              f"{sym} is a genuine featmgru.def export (ordinal "
              f"{feat_by_name.get(sym, '?')}), not invented")
        ordinal = feat_by_name.get(sym, 0)
        check(ordinal not in featmgr_absent,
              f"{sym} is not ABSENT in featmgru.def", f"ordinal {ordinal}")
        feat_ords.append(ordinal)
    base = euser_count
    feat_iat = [rd(blob, code_off + text_size + 4 * (base + k))
                for k in range(feat_count)]
    check(feat_iat == feat_ords, "FEATMGR IAT ordinals match the genuine def, in order",
          f"{feat_iat} != {feat_ords}")

    print("== ordinal provenance ==")
    if EUSER_IMAGE.exists():
        staged = rd(EUSER_IMAGE.read_bytes(), 92)
        check(staged == len(euser_names),
              "staged EUSER.DLL export count equals euseru.def's ordinals",
              f"{staged} vs {len(euser_names)}")
    else:
        print(f"  skip {EUSER_IMAGE} absent: ordinal provenance unverified")

    print("== documented FEATMGR fallback ==")
    stubs = json.loads((CHUNK / "obj" / "aknpictograph_stubs.json").read_text())
    check(stubs["stubs"] == [],
          "stub manifest is empty: no FeatureManager port stubs remain",
          str(stubs["stubs"]))
    exported = {n for _, n in def_entries}
    check(not (set(EXPECTED_FEATMGR) & exported),
          "no FeatureManager import is exported")
    return finish()


def finish():
    if failures:
        print(f"FAIL: {len(failures)} check(s) failed")
        return 1
    print("PASS: genuine AKNPICTOGRAPH.DLL build contract holds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
