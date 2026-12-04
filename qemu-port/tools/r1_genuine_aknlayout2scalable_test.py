#!/usr/bin/env python3
"""r1_genuine_aknlayout2scalable_test.py -- verify the GENUINE
AknLayout2Scalable.DLL without QEMU.

The DLL is built by genuine/aknlayout2scalable/build_aknlayout2scalable.py
from the unmodified upstream source named by
upstream-symbian/oss.FCL.sf.mw.uiresources/layouts/aknlayout2/group/
AknLayout2Scalable.mmp (targettype DLL, UID2 0x1000008d,
UID3 0x102040d7, single source src/AknLayout2Scalable.cpp).  It is the
provider 10281F13.DLL (the AknLayout2 layout-instance ECOM plugin)
imports for its 15 AknLayoutScalableDecodeSupport decode entry points
-- the last hard gap tools/r1_genuine_s60stage_test.py reported.
Checks (build-contract test, no kernel needed):

1. E32 validity -- tools/e32read.py accepts the packed image.
2. Frame -- UID1 = KDynamicLibraryUidValue, UID2 = 0x1000008d,
   UID3 = 0x102040d7 (the MMP's SECUREID); UID checksum and header CRC
   recomputed and compared.
3. PE2 format -- KImageDll flag set, header format V, PE2 import format.
4. Export directory -- exactly the 103 genuine EABI def ordinals, every
   target inside code and before the IAT, none duplicated.
5. The 15 ordinals 10281F13.DLL imports are IMPLEMENTED, not trap
   slots: no `push <ordinal>; jmp ...` E32MissingExportTrap stub, each
   target distinct, real code before the IAT.
6. Closure cross-check -- every aknlayout2scalable ordinal 10281F13.DLL
   actually imports is inside the built image's export count.

Usage (from qemu-port/):
  python3 tools/r1_genuine_aknlayout2scalable_test.py [--build]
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
DLL = BUILD / "AKNLAYOUT2SCALABLE.DLL"
PLUGIN = BUILD / "10281F13.DLL"          # the importing ECOM plugin
GEN = PORT / "genuine" / "aknlayout2scalable"
UP_UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
DEF = (UP_UIRES / "layouts" / "aknlayout2" / "EABI" /
       "AknLayout2ScalableU.DEF")

KDYNAMIC_LIBRARY_UID = 0x10000079
KImageDll = 0x00000001
KImageImpFmt_PE2 = 0x20000000
CODE_BASE = 0x400000

# The 15 ordinals 10281F13.DLL imports (its PE2 IAT, in IAT order), with
# the genuine EABI def symbol each ordinal must carry.
PLUGIN_IMPORTS = [
    (27, "_ZN30AknLayoutScalableDecodeSupport10WindowLineER28TAknWindowComponentLayoutImpPK17SCompDataImplData"),
    (28, "_ZN30AknLayoutScalableDecodeSupport10WindowLineER28TAknWindowComponentLayoutImpPK17SCompDataImplDataiii"),
    (29, "_ZN30AknLayoutScalableDecodeSupport11TableLimitsEPKt"),
    (30, "_ZN30AknLayoutScalableDecodeSupport11WindowTableER28TAknWindowComponentLayoutImpPK17SCompDataImplDatai"),
    (31, "_ZN30AknLayoutScalableDecodeSupport11WindowTableER28TAknWindowComponentLayoutImpPK17SCompDataImplDataiiii"),
    (32, "_ZN30AknLayoutScalableDecodeSupport8TextLineER26TAknTextComponentLayoutImpPK17SCompDataImplData"),
    (33, "_ZN30AknLayoutScalableDecodeSupport8TextLineER26TAknTextComponentLayoutImpPK17SCompDataImplDataiii"),
    (34, "_ZN30AknLayoutScalableDecodeSupport9TextTableER26TAknTextComponentLayoutImpPK17SCompDataImplDatai"),
    (35, "_ZN30AknLayoutScalableDecodeSupport9TextTableER26TAknTextComponentLayoutImpPK17SCompDataImplDataiiii"),
    (70, "_ZN30AknLayoutScalableDecodeSupport15ParameterLimitsER36TAknLayoutScalableParameterLimitsImpPK17SCompDataImplDatai"),
    (71, "_ZN30AknLayoutScalableDecodeSupport20ParameterLimitsTableER36TAknLayoutScalableParameterLimitsImpPK17SCompDataImplDataii"),
    (98, "_ZN30AknLayoutScalableDecodeSupport18GetParamLimitsByIdER36TAknLayoutScalableParameterLimitsImpPK17SCompDataImplDataii"),
    (99, "_ZN30AknLayoutScalableDecodeSupport20GetComponentTypeByIdER31TAknLayoutScalableComponentTypePK17SCompDataImplDatai"),
    (100, "_ZN30AknLayoutScalableDecodeSupport20GetTextComponentByIdER26TAknTextComponentLayoutImpPK17SCompDataImplDataiiii"),
    (101, "_ZN30AknLayoutScalableDecodeSupport22GetWindowComponentByIdER28TAknWindowComponentLayoutImpPK17SCompDataImplDataiiii"),
]

ok = True


def report(name, good, detail=""):
    global ok
    ok = ok and bool(good)
    print("  [%s] %s%s" % ("PASS" if good else "FAIL", name,
                           "" if good else ": " + detail))


def parse_def(path):
    """Genuine EABI def -> {ordinal: mangled-name} (positional order)."""
    out = {}
    for line in path.read_text(errors="replace").splitlines():
        code = line.split(";")[0].strip().lstrip("\t")
        if not code or code.upper().startswith("EXPORTS"):
            continue
        if "@" not in code:
            continue
        name = code.rsplit("@", 1)[0].strip()
        ordinal = int(code.rsplit("@", 1)[1].split()[0])
        out.setdefault(ordinal, name)
    return out


def trap_sig(blob, code_off, target):
    """`push <ordinal>; jmp E32MissingExportTrap` (the port's def-file
    missing-export stub): 0x68 imm32 / 0x6A imm8 followed by jmp rel32."""
    opcode = blob[code_off + target]
    if opcode == 0x68:  # push imm32
        return blob[code_off + target + 5] == 0xE9
    if opcode == 0x6A:  # push imm8
        return blob[code_off + target + 2] == 0xE9
    return False


def plugin_imports_15(blob):
    """The aknlayout2scalable ordinals 10281F13.DLL's PE2 IAT carries."""
    imp_off = struct.unpack_from("<I", blob, 108)[0]
    text_size = struct.unpack_from("<I", blob, 96)[0]
    code_off = struct.unpack_from("<I", blob, 100)[0]
    dll_refs = struct.unpack_from("<i", blob, 84)[0]
    found = []
    pos = 0
    for b in range(dll_refs):
        name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * b)
        stop = blob.index(b"\0", imp_off + name_off)
        pname = blob[imp_off + name_off:stop].decode("ascii", "replace")
        ords = [struct.unpack_from("<I", blob,
                                   code_off + text_size + 4 * (pos + k))[0]
                for k in range(count)]
        pos += count
        if pname.startswith("aknlayout2scalable"):
            found = ords
    return found


def main():
    global ok
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true",
                    help="run build_aknlayout2scalable.py before checking")
    args = ap.parse_args()

    print("=== r1_genuine_aknlayout2scalable_test.py ===")

    if args.build or not DLL.exists():
        r = subprocess.run([sys.executable,
                            str(GEN / "build_aknlayout2scalable.py")],
                           capture_output=True, text=True)
        report("build_aknlayout2scalable.py builds AKNLAYOUT2SCALABLE.DLL",
               r.returncode == 0, r.stdout[-400:] + r.stderr[-400:])

    # 1. e32read accepts the image.
    r = subprocess.run([sys.executable, str(HERE / "e32read.py"), str(DLL)],
                       capture_output=True, text=True)
    report("e32read accepts AKNLAYOUT2SCALABLE.DLL", r.returncode == 0,
           r.stdout + r.stderr)
    print("    " + " | ".join(r.stdout.strip().splitlines()[-2:]))

    blob = DLL.read_bytes()

    # 2. Frame UIDs / checksum / CRC.
    uid1, uid2, uid3, uid_chk = struct.unpack_from("<4I", blob, 0)
    report("UID1 is KDynamicLibraryUidValue",
           uid1 == KDYNAMIC_LIBRARY_UID, hex(uid1))
    report("UID2 is 0x1000008d (DLL)", uid2 == 0x1000008d, hex(uid2))
    report("UID3 is 0x102040d7 (AknLayout2Scalable.mmp)",
           uid3 == 0x102040d7, hex(uid3))
    from mke32 import crc32_symbian, uid_checksum, KImageCrcInitialiser
    report("UID checksum valid",
           uid_chk == uid_checksum(KDYNAMIC_LIBRARY_UID, 0x1000008d,
                                   0x102040d7), hex(uid_chk))
    code_off = struct.unpack_from("<I", blob, 100)[0]
    hdr_crc, = struct.unpack_from("<I", blob, 20)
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

    # 4. Export directory matches the genuine EABI def positionally.
    defmap = parse_def(DEF)
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    report("export count matches genuine EABI def (103)",
           exp_count == len(defmap) == 103, str(exp_count))
    text_size = struct.unpack_from("<I", blob, 96)[0]
    by_target = {}
    all_in_code = True
    for ordinal in sorted(defmap):
        (target,) = struct.unpack_from("<I", blob, exp_off + 4 * (ordinal - 1))
        if not 0 <= target < text_size:
            all_in_code = False
            report("ordinal %d target inside code" % ordinal, False,
                   hex(target))
        by_target.setdefault(target, []).append(ordinal)
    report("all 103 export targets inside code", all_in_code)
    # Identical complete/base ctor bodies fold to one address (the same
    # ICF the genuine ARM toolchain applies to C1/C2 pairs); every other
    # ordinal must own its target.
    non_ctor = [os_ for t, os_ in by_target.items() if len(os_) > 1
                and not all("C1E" in defmap[o] or "C2E" in defmap[o]
                            for o in os_)]
    report("folded targets are only C1/C2 ctor pairs", not non_ctor,
           str(non_ctor))
    folded = sum(len(os_) - 1 for os_ in by_target.values())
    report("103 ordinals -> %d code targets (ctor pairs fold)" %
           len(by_target), len(by_target) == 103 - folded,
           "%d distinct" % len(by_target))

    # 5. The 15 ordinals 10281F13.DLL imports are IMPLEMENTED, not traps.
    for ordinal, want_name in PLUGIN_IMPORTS:
        (target,) = struct.unpack_from("<I", blob, exp_off + 4 * (ordinal - 1))
        is_trap = trap_sig(blob, code_off, target)
        report("ordinal %d implemented (no trap stub)" % ordinal,
               not is_trap and 0 <= target < text_size,
               "trap stub at code+%#x" % target if is_trap else "")
        in_def = defmap.get(ordinal) == want_name
        report("ordinal %d carries the genuine def symbol" % ordinal,
               in_def, defmap.get(ordinal, "<absent>"))
    # ... every target distinct, none pointing at the IAT
    distinct = len({struct.unpack_from("<I", blob,
                                       exp_off + 4 * (o - 1))[0]
                    for o, _ in PLUGIN_IMPORTS})
    report("the 15 imported ordinals resolve to 15 distinct code targets",
           distinct == 15, str(distinct))

    # 6. Cross-image closure: 10281F13.DLL's aknlayout2scalable IAT
    #    ordinals must all be inside this image's export count.
    if PLUGIN.exists():
        pblob = PLUGIN.read_bytes()
        ords = plugin_imports_15(pblob)
        report("10281F13.DLL imports exactly the 15 decode ordinals",
               sorted(set(ords)) == sorted(o for o, _ in PLUGIN_IMPORTS),
               str(sorted(set(ords))))
        over = [o for o in set(ords) if not 1 <= o <= exp_count]
        report("every 10281F13.DLL import ordinal inside export count",
               not over, str(over))
    else:
        report("10281F13.DLL present for the cross-image closure check",
               False, str(PLUGIN))

    print("=== %s ===" % ("PASS" if ok else "FAIL"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
