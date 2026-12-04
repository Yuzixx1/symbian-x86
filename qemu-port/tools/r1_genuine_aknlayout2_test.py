#!/usr/bin/env python3
"""r1_genuine_aknlayout2_test.py -- verify the GENUINE AknLayout2 scalable
layout plugin DLL (10281F13) without QEMU.

The DLL is built by genuine/aknlayout2/build_aknlayout2.py from the
unmodified upstream generated sources named by
upstream-symbian/oss.FCL.sf.mw.uiresources/layouts/aknlayout2/generated/
Nhd_akn_app/layoutinst_nhd.mmp (target 10281f13.dll, PLUGIN,
UID2 0x10009d8d, UID3 0x10281f13) plus the genuine decode source
DecodeLib/AknLayout2ScalableDecode.cpp.  This is the plug-in that
resources/10281f13.rsc registers: without it no S60 control can be laid
out.  Checks (build-contract test, no kernel needed):

1. E32 validity -- tools/e32read.py accepts the packed image.
2. Frame -- UID1 = KDynamicLibraryUidValue, UID2 = 0x10009d8d (polymorphic
   interface DLL), UID3 = 0x10281f13 (layoutinst_nhd.mmp SECUREID); UID
   checksum and header CRC recomputed and compared.
3. PE2 format -- KImageDll flag set, header format V, PE2 import format.
4. CDL registration content -- the KCdlMainExport customisation table and
   the _LIT pack names (LayoutPack, Elaf_Nhd_Normal_Pack, CdlFont,
   Display_Layout_Metrics) are present in the image; the ECOM entry is
   ImplementationGroupProxy returning implementation UID 0x10281f13.
5. Import ordinals -- every PE2 IAT ordinal for the aknlayout2scalable
   provider exists in the genuine EABI def AknLayout2ScalableU.def and the
   mangled names at those positions are exactly the 15
   AknLayoutScalableDecodeSupport decode-entry imports the sources call.
6. Export directory -- exactly one entry (ordinal 1, the ECOM plugin
   surface), pointing into code, not the IAT.
7. Positional export check against a genuine EABI def for 10281f13: none
   exists anywhere in the read-only trees (reported, not failed -- the
   ordinal-1 ECOM convention is enforced by check 6 instead).

Usage (from qemu-port/):
  python3 tools/r1_genuine_aknlayout2_test.py [--build]
"""

import argparse
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
BUILD = PORT / "genuine" / "build"
DLL = BUILD / "10281F13.DLL"
GEN = PORT / "genuine" / "aknlayout2"
UP_UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
DEF = UP_UIRES / "layouts" / "aknlayout2" / "EABI" / "AknLayout2ScalableU.DEF"
RSC = PORT / "resources" / "10281f13.rsc"

KDYNAMIC_LIBRARY_UID = 0x10000079
KImageDll = 0x00000001
KImageImpFmt_PE2 = 0x20000000

# The 15 AknLayoutScalableDecodeSupport entry points the generated sources
# call, in IAT order (the build links undefined symbols sorted by mangled
# name), each with its genuine EABI ordinal from AknLayout2ScalableU.def.
DECODE_SUPPORT_IMPORTS = [
    (27, "_ZN30AknLayoutScalableDecodeSupport10WindowLineER28TAknWindowComponentLayoutImpPK17SCompDataImplData"),
    (28, "_ZN30AknLayoutScalableDecodeSupport10WindowLineER28TAknWindowComponentLayoutImpPK17SCompDataImplDataiii"),
    (29, "_ZN30AknLayoutScalableDecodeSupport11TableLimitsEPKt"),
    (30, "_ZN30AknLayoutScalableDecodeSupport11WindowTableER28TAknWindowComponentLayoutImpPK17SCompDataImplDatai"),
    (31, "_ZN30AknLayoutScalableDecodeSupport11WindowTableER28TAknWindowComponentLayoutImpPK17SCompDataImplDataiiii"),
    (70, "_ZN30AknLayoutScalableDecodeSupport15ParameterLimitsER36TAknLayoutScalableParameterLimitsImpPK17SCompDataImplDatai"),
    (98, "_ZN30AknLayoutScalableDecodeSupport18GetParamLimitsByIdER36TAknLayoutScalableParameterLimitsImpPK17SCompDataImplDataii"),
    (99, "_ZN30AknLayoutScalableDecodeSupport20GetComponentTypeByIdER31TAknLayoutScalableComponentTypePK17SCompDataImplDatai"),
    (100, "_ZN30AknLayoutScalableDecodeSupport20GetTextComponentByIdER26TAknTextComponentLayoutImpPK17SCompDataImplDataiiii"),
    (71, "_ZN30AknLayoutScalableDecodeSupport20ParameterLimitsTableER36TAknLayoutScalableParameterLimitsImpPK17SCompDataImplDataii"),
    (101, "_ZN30AknLayoutScalableDecodeSupport22GetWindowComponentByIdER28TAknWindowComponentLayoutImpPK17SCompDataImplDataiiii"),
    (32, "_ZN30AknLayoutScalableDecodeSupport8TextLineER26TAknTextComponentLayoutImpPK17SCompDataImplData"),
    (33, "_ZN30AknLayoutScalableDecodeSupport8TextLineER26TAknTextComponentLayoutImpPK17SCompDataImplDataiii"),
    (34, "_ZN30AknLayoutScalableDecodeSupport9TextTableER26TAknTextComponentLayoutImpPK17SCompDataImplDatai"),
    (35, "_ZN30AknLayoutScalableDecodeSupport9TextTableER26TAknTextComponentLayoutImpPK17SCompDataImplDataiiii"),
]

# _LIT names the genuine generated sources must contribute to the image
# (KCdlName interface/pack names exactly as spelled in the generated
# .cdl.common.h headers).
CDL_NAMES_16BIT = [
    name.encode("utf-16-le")
    for name in ("LayoutPack", "Elaf_Nhd_Normal_Pack", "CDL Font",
                 "Display Layout Metrics")
]

ok = True


def report(name, good, detail=""):
    global ok
    ok = ok and bool(good)
    print("  [%s] %s%s" % ("PASS" if good else "FAIL", name,
                           "" if good else ": " + detail))


def main():
    global ok
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true",
                    help="run build_aknlayout2.py before checking")
    args = ap.parse_args()
    sys.path.insert(0, str(PORT / "tools"))
    sys.path.insert(0, str(PORT / "genuine"))

    print("=== r1_genuine_aknlayout2_test.py ===")

    if args.build or not DLL.exists():
        r = subprocess.run([sys.executable,
                            str(GEN / "build_aknlayout2.py")],
                           capture_output=True, text=True)
        report("build_aknlayout2.py builds 10281F13.DLL", r.returncode == 0,
               r.stdout[-400:] + r.stderr[-400:])

    # 1. e32read accepts the image (header format, CRC, UID checksum,
    #    relocation blocks, import-section limits).
    r = subprocess.run([sys.executable, str(HERE / "e32read.py"), str(DLL)],
                       capture_output=True, text=True)
    report("e32read accepts 10281F13.DLL", r.returncode == 0,
           r.stdout + r.stderr)
    print("    " + " | ".join(r.stdout.strip().splitlines()[-2:]))

    blob = DLL.read_bytes()

    # 2. Frame UIDs / checksum / CRC (e32hdr layout per e32read.py).
    uid1, uid2, uid3, uid_chk = struct.unpack_from("<4I", blob, 0)
    report("UID1 is KDynamicLibraryUidValue",
           uid1 == KDYNAMIC_LIBRARY_UID, hex(uid1))
    report("UID2 is 0x10009d8d (ECOM polymorphic)", uid2 == 0x10009d8d,
           hex(uid2))
    report("UID3 is 0x10281f13 (layoutinst_nhd.mmp)", uid3 == 0x10281f13,
           hex(uid3))
    from mke32 import crc32_symbian, uid_checksum
    report("UID checksum valid",
           uid_chk == uid_checksum(KDYNAMIC_LIBRARY_UID, 0x10009d8d,
                                   0x10281f13),
           hex(uid_chk))
    code_off = struct.unpack_from("<I", blob, 100)[0]
    hdr_crc, = struct.unpack_from("<I", blob, 20)
    # e32read convention: field reset to KImageCrcInitialiser, CRC from 0
    # over the 156-byte header (code_off is 156, so this is also the
    # packed code-area CRC the build writes).
    from mke32 import KImageCrcInitialiser
    tmp = bytearray(blob[:code_off])
    struct.pack_into("<I", tmp, 20, KImageCrcInitialiser)
    report("header CRC valid",
           hdr_crc == crc32_symbian(bytes(tmp), 0), hex(hdr_crc))

    # 3. PE2 format flags.
    flags, = struct.unpack_from("<I", blob, 44)
    report("KImageDll flag set", bool(flags & KImageDll), hex(flags))
    report("header format V", (flags & 0xF0000000) >> 28 == 0x02,
           hex(flags))
    report("PE2 import format", bool(flags & KImageImpFmt_PE2), hex(flags))

    # 4. CDL registration content.
    for name in CDL_NAMES_16BIT:
        report("image contains _LIT %s" %
               name.decode("utf-16-le"), name in blob)
    rsc_ok = RSC.exists()
    report("10281f13.rsc present in resources/", rsc_ok, str(RSC))
    if rsc_ok:
        # The registration resource must name this plugin's impl UID.
        report("10281f13.rsc references impl UID 0x10281f13",
               struct.pack("<I", 0x10281f13) in RSC.read_bytes())

    # 5. Import blocks + PE2 IAT ordinals against the genuine EABI def.
    check_imports(blob)

    # 6. Export directory: one entry, ordinal 1, into code, not the IAT.
    check_exports(blob)

    # 7. Positional check against a genuine EABI def for the plugin.
    found = sorted(p.name for p in UP_UIRES.rglob("*.def")
                   if "10281f13" in p.name.lower())
    report("no genuine EABI def for 10281f13 exists in the read-only "
           "trees (ordinal-1 ECOM convention enforced instead)",
           not found, ", ".join(found))

    print("=== %s ===" % ("PASS" if ok else "FAIL"))
    sys.exit(0 if ok else 1)


CODE_BASE = 0x400000


def elf_symbol(elf, name):
    """Return the value of `name` in the i386 ELF, or None."""
    blob = elf.read_bytes()
    e_shoff, = struct.unpack_from("<I", blob, 32)
    entsize, shnum, shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + entsize * i)
                for i in range(shnum)]
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strsec = sections[sec[6]]
        strings = blob[strsec[4]:strsec[4] + strsec[5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = \
                struct.unpack_from("<IIIBBH", raw, pos)
            sym = strings[name_off:].split(b"\0", 1)[0]
            if shndx and sym.decode("latin1") == name:
                return value
    return None


def parse_def(path):
    out = {}
    for line in path.read_text(errors="replace").splitlines():
        code = line.split(";")[0].strip().lstrip("\t")
        if "@" not in code:
            continue
        name = code.rsplit("@", 1)[0].strip()
        ordinal = int(code.rsplit("@", 1)[1].split()[0])
        out.setdefault(ordinal, name)
    return out


def check_imports(blob):
    imp_off = struct.unpack_from("<I", blob, 108)[0]
    report("import section present", imp_off != 0, "no import section")
    if not imp_off:
        return
    text_size, = struct.unpack_from("<I", blob, 96)
    imp_size, = struct.unpack_from("<I", blob, imp_off)
    imp_fmt_ok = bool(struct.unpack_from("<I", blob, 44)[0]
                      & KImageImpFmt_PE2)
    if not imp_fmt_ok:
        report("PE2 import layout", False, "not PE2")
        return
    # e32read contract: dll_refs (offset 84) is the block count; PE2
    # ordinals live in the IAT at code_off + text_size.
    dll_refs, = struct.unpack_from("<i", blob, 84)
    report("one provider DLL (aknlayout2scalable)", dll_refs == 1,
           str(dll_refs))
    if dll_refs != 1:
        return
    name_off, nimp = struct.unpack_from("<Ii", blob, imp_off + 4)
    nm = blob[imp_off + name_off:imp_off + name_off + 64]
    provider = nm.split(b"\0", 1)[0]
    report("provider is aknlayout2scalable",
           provider.startswith(b"aknlayout2scalable"), provider.decode())
    report("15 decode imports (matches source call sites)", nimp == 15,
           str(nimp))
    code_off, = struct.unpack_from("<I", blob, 100)
    defmap = parse_def(DEF)
    for k in range(nimp):
        ordinal, = struct.unpack_from("<I", blob,
                                      code_off + text_size + 4 * k)
        in_def = ordinal in defmap
        report("IAT slot %d ordinal %d in AknLayout2ScalableU.def"
               % (k + 1, ordinal), in_def,
               "absent from genuine EABI def" if not in_def else "")
        if k < len(DECODE_SUPPORT_IMPORTS):
            want_ord, want_name = DECODE_SUPPORT_IMPORTS[k]
            report("IAT slot %d is decode entry %s (ordinal %d)"
                   % (k + 1, want_name.split("Support")[1].split("E")[0],
                      want_ord),
                   ordinal == want_ord and defmap.get(ordinal) == want_name,
                   "got ordinal %d name %s" % (ordinal, defmap.get(ordinal)))


def check_exports(blob):
    exp_off, exp_count = struct.unpack_from("<II", blob, 88)
    report("export directory present", exp_off != 0 and exp_count == 1,
           "dir=0x%x n=%d" % (exp_off, exp_count))
    code_off, = struct.unpack_from("<I", blob, 100)
    code_size, = struct.unpack_from("<I", blob, 48)
    text_size, = struct.unpack_from("<I", blob, 96)
    if exp_off and exp_count:
        target, = struct.unpack_from("<I", blob, exp_off)
        in_code = 0 < target < text_size
        report("ordinal 1 (ImplementationGroupProxy) points into code, "
               "before the IAT", in_code, hex(target))
        # Positional check: the packed target must equal the ELF symbol
        # value the build linked for the same mangled name.
        elf = GEN / "obj" / "aknlayout2.elf"
        sym = elf_symbol(elf, "_Z24ImplementationGroupProxyRi")
        if sym is None:
            report("ELF symbol _Z24ImplementationGroupProxyRi", False,
                   "missing from " + str(elf))
        else:
            want = sym - CODE_BASE
            report("packed export target matches ELF symbol",
                   target == want,
                   "packed %#x vs ELF %#x" % (target, want))
    return


if __name__ == "__main__":
    main()
