#!/usr/bin/env python3
"""r1_genuine_freetype_test.py -- structural proof for the GENUINE FreeType
rasterizer plugin.

Builds and validates genuine/build/FREETYPE.DLL, the PE2 E32 PLUGIN image
(targettype PLUGIN, UID2 0x10009D8D, UID3 0x100012A7) produced by
genuine/fonts/freetype/build_freetype.py from read-only upstream sources:

  oss.FCL.sf.os.textandloc/fontservices/freetypefontrasteriser/group/FREETYPE.MMP
  -> src/FTRAST2.CPP (the COpenFontRasterizer wrapper + ECOM proxy) and the
     bundled FreeType 2.2.1 C sources named by the MMP.

No QEMU: this is the build-path gate. Every check is a property of the image
bytes plus the intermediate ELF:

  1. tools/e32read.py accepts the header/CRC/relocation/import structure.
  2. Identity: UID1 = KDynamicLibraryUidValue, UID2/UID3 are the MMP's
     0x10009D8D / 0x100012A7, KImageDll set, PE2 import format, V header.
  3. Positional export check against eabi/ftU.def: 13 slots in ordinal
     order. Slots the def marks ABSENT (the helper classes' typeinfo and
     vtables) must be null; real slots must point at the ELF symbols the def
     names -- EXCEPT ordinal 1, which the build rebinds to the ECOM plugin
     contract _Z24ImplementationGroupProxyRi (ImplementationGroupProxy(TInt&),
     pluginfw UnloadPolicy.cpp KImplementationGroupProxy; every TARGETTYPE
     PLUGIN in this port binds ord 1 there, so ECOM's RLibrary::Lookup(1) scan
     finds the implementation UID -- boot-verified ph21a). NewL stays in the
     image un-exported, reached only through the proxy table row. Ord 13 is
     the CFreeTypeRasterizer vtable; the typeinfo slot (ord 7) is not
     emittable under -fno-rtti and must be the E32MissingExportTrap stub
     (same policy as the gdi/fntstr builds).
  4. PE2 import blocks: one block per provider in resolution order
     (euser, efsrv, fntstr, ecom, gdi), and every IAT slot carries the
     genuine ordinal of the symbol its thunk jumps through, resolved from
     that provider's own .def file.
  5. Provenance: the FreeType engine entry points (FT_Init_FreeType etc.)
     linked in, the ECOM implementation UID 0x101F7F5E from
     IMPLEMENTATION_PROXY_ENTRY is in the proxy table, and every MMP source
     exists in the read-only upstream tree.

Run from qemu-port/:
  python3 tools/r1_genuine_freetype_test.py            # build then validate
  python3 tools/r1_genuine_freetype_test.py --no-build # validate existing

Exit 0 = all rows PASS.
"""

import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine" / "fonts" / "freetype"))
import genuine_build as gb          # noqa: E402 (parse_def)
import build_freetype as bft        # noqa: E402 (parse_ft_def, mmp_sources)

from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402

OUT = PORT / "genuine" / "build" / "FREETYPE.DLL"
ELF = PORT / "genuine" / "fonts" / "freetype" / "obj" / "freetype.elf"
TRAPS_JSON = PORT / "genuine" / "fonts" / "freetype" / "obj" / \
    "freetype_traps.json"
MMP = UP / "fontservices/freetypefontrasteriser/group/FREETYPE.MMP"
DEF_FILE = UP / "fontservices/freetypefontrasteriser/eabi/ftU.def"

UID1_DLL = 0x10000079          # KDynamicLibraryUidValue
UID2 = 0x10009D8D              # targettype PLUGIN (polymorphic interface DLL)
UID3 = 0x100012A7              # freetype.dll UID3 from FREETYPE.MMP
K_IMAGE_DLL = 0x00000001
K_IMAGE_HDR_FMT_V = 0x02000000
K_IMAGE_IMP_FMT_PE2 = 0x20000000
K_IMAGE_IMP_FMT_MASK = 0xF0000000
K_CODE_SEG_ID_OFFSET = 12
ECOM_IMPL_UID = 0x101F7F5E     # IMPLEMENTATION_PROXY_ENTRY in FTRAST2.CPP

# EUSER keeps the petran-style provider name; other blocks are "<key>.dll".
EUSER_PE2_NAME = b"euser{000a0000}[100039e5].dll"

PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": REPO / "kernelhwsrv/userlibandfileserver/fileserver/eabi/efsrvu.def",
    "fntstr": UP / "fontservices/fontstore/eabi/fntstr2U.def",
    "ecom": (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
             "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" /
             "EComu.def"),
    "gdi": REPO / "upstream-symbian/oss.FCL.sf.os.graphics/graphicsdeviceinterface"
           "/gdi/eabi/GDI2U.def",
}

# FreeType engine entry points that must have linked into the image.
FT_ENGINE_SYMBOLS = (
    "FT_Init_FreeType",
    "FT_Done_FreeType",
    "FT_New_Memory_Face",
    "FT_Render_Glyph",
)


def elf_symbols(blob):
    """{name: value} from an ELF32-i386 symtab (defined symbols only)."""
    e_shoff, = struct.unpack_from("<I", blob, 32)
    entsize, shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * entsize)
                for i in range(shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strsec = sections[sec[6]]
        strings = blob[strsec[4]:strsec[4] + strsec[5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                                "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def read_pe2_imports(blob, imp_off, dll_refs):
    """[(key, count)] in PE2 import-section order."""
    blocks = []
    for i in range(dll_refs):
        name_off, count = struct.unpack_from("<II", blob, imp_off + 4 + 8 * i)
        name_at = imp_off + name_off
        name = blob[name_at:blob.index(b"\0", name_at)]
        key = "euser" if name == EUSER_PE2_NAME else name.decode()
        if key.endswith(".dll"):
            key = key[:-4]
        blocks.append((key, count))
    return blocks


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="validate the existing image without rebuilding")
    args = ap.parse_args()

    if not args.no_build:
        print("== building genuine FREETYPE.DLL from the MMP sources ==",
              flush=True)
        r = subprocess.run(
            [sys.executable, str(PORT / "genuine/fonts/freetype/build_freetype.py")],
            capture_output=True, text=True)
        tail = "\n".join(((r.stdout or "") + (r.stderr or ""))
                         .splitlines()[-6:])
        print(tail)
        if r.returncode:
            print("FAIL: build_freetype.py exited non-zero")
            return 1

    failures = []
    if not OUT.exists():
        print(f"FAIL: {OUT} not built")
        return 1
    blob = OUT.read_bytes()
    if len(blob) < 156:
        print(f"FAIL: image too small ({len(blob)} bytes)")
        return 1

    # -- 1. the port's own validator --------------------------------------
    r = subprocess.run([sys.executable, str(TOOLS / "e32read.py"),
                        str(OUT), "--quiet"], capture_output=True, text=True)
    if r.returncode:
        failures.append("e32read: " + (r.stdout or r.stderr).strip())
    print(f"row1 e32read        {'PASS' if r.returncode == 0 else 'FAIL'}")

    # -- 2. identity -------------------------------------------------------
    uid1, uid2, uid3, _chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    code_size, = struct.unpack_from("<i", blob, 48)
    entry, = struct.unpack_from("<I", blob, 72)
    code_base, = struct.unpack_from("<I", blob, 76)
    dll_refs, = struct.unpack_from("<i", blob, 84)
    exp_off, = struct.unpack_from("<I", blob, 88)
    exp_count, = struct.unpack_from("<i", blob, 92)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off = struct.unpack_from("<I", blob, 100)[0]
    imp_off, = struct.unpack_from("<I", blob, 108)

    if uid1 != UID1_DLL:
        failures.append(f"uid1 {uid1:#x} != KDynamicLibraryUidValue")
    if (uid2, uid3) != (UID2, UID3):
        failures.append(f"uid2/uid3 {uid2:#x}/{uid3:#x} != "
                        f"{UID2:#x}/{UID3:#x}")
    if not flags & K_IMAGE_DLL:
        failures.append("KImageDll flag clear")
    if (flags & K_IMAGE_IMP_FMT_MASK) != K_IMAGE_IMP_FMT_PE2:
        failures.append("import format is not PE2")
    if (flags & 0x0F000000) != K_IMAGE_HDR_FMT_V:
        failures.append("header format is not V")
    if entry + K_CODE_SEG_ID_OFFSET + 4 > code_size:
        failures.append("entry + codeseg-id slot outside code")
    print(f"row2 identity        "
          f"{'PASS' if not failures else 'FAIL'} "
          f"(uid2={uid2:#010x} uid3={uid3:#010x} "
          f"dll_flag={bool(flags & K_IMAGE_DLL)} pe2=pe2)")

    # -- 3. positional export check against eabi/ftU.def ------------------
    exports = bft.parse_ft_def(DEF_FILE)
    # Ordinal 1 is the ECOM plugin contract, not ftU.def's NewL: the build
    # rebinds it to _Z24ImplementationGroupProxyRi (build_freetype.py
    # KECOMProxyExport; UnloadPolicy.cpp KImplementationGroupProxy = 1), so
    # the gate must expect the same symbol the image exports there.
    exports = [(o, bft.KECOM_PROXY_EXPORT if o == 1 else n, a)
               for o, n, a in exports]
    trapped = {}
    if TRAPS_JSON.exists():
        manifest = json.loads(TRAPS_JSON.read_text())
        trapped = {t["name"]: t["ordinal"] for t in manifest["trapped"]}
    else:
        failures.append(f"missing trap manifest {TRAPS_JSON}")

    if exp_count != len(exports):
        failures.append(f"export count {exp_count} != {len(exports)} "
                        "ftU.def entries")
    elif not exp_off:
        failures.append("export directory offset is 0")

    if ELF.exists():
        symbols = elf_symbols(ELF.read_bytes())
    else:
        failures.append(f"missing intermediate ELF {ELF}")
        symbols = {}

    verified = absent_ok = trapped_ok = 0
    exp_fail_before = len(failures)
    for index, (ordinal, name, is_absent) in enumerate(exports):
        if index >= exp_count:
            break
        target, = struct.unpack_from("<I", blob, exp_off + 4 * index)
        if is_absent:
            if target != 0:
                failures.append(f"ord {ordinal} {name}: ABSENT slot must be "
                                f"null, got {target:#x}")
            else:
                absent_ok += 1
            continue
        if name in trapped:
            # trap stub: `push <ordinal>` then `jmp E32MissingExportTrap`
            # (6a imm8 for small ordinals, 68 imm32 otherwise)
            file_off = code_off + target
            if blob[file_off] == 0x6A and blob[file_off + 1] == ordinal \
                    and blob[file_off + 2] == 0xE9:
                trapped_ok += 1
            elif blob[file_off] == 0x68 and \
                    struct.unpack_from("<I", blob, file_off + 1)[0] == \
                    ordinal and blob[file_off + 5] == 0xE9:
                trapped_ok += 1
            else:
                failures.append(f"ord {ordinal} {name}: trap stub malformed "
                                f"({blob[file_off:file_off + 10].hex()})")
            continue
        want = symbols.get(name)
        if want is None:
            failures.append(f"ord {ordinal} {name}: no ELF symbol")
        elif want - code_base != target:
            failures.append(f"ord {ordinal} {name}: export {target:#x} != "
                            f"symbol {want - code_base:#x}")
        else:
            verified += 1
    exp_status = "PASS" if len(failures) == exp_fail_before else "FAIL"
    print(f"row3 exports ftU.def {exp_status} "
          f"(count={exp_count}, real={verified}, absent-null={absent_ok}, "
          f"trap={trapped_ok})")

    # -- 4. PE2 import blocks and IAT ordinals ------------------------------
    fail_before = len(failures)
    blocks = read_pe2_imports(blob, imp_off, dll_refs) if dll_refs else []
    if not blocks:
        failures.append("no PE2 import blocks")
    else:
        expected_order = tuple(k for k, _ in bft.PROVIDER_DEFS)
        got_order = tuple(k for k, _ in blocks)
        if got_order != expected_order:
            failures.append(f"provider order {got_order} != {expected_order}")
        if len(blocks) > K_MAX_IMPORT_DLLS:
            failures.append(f"{len(blocks)} providers > K_MAX_IMPORT_DLLS")

        nslots = sum(c for _, c in blocks)
        ordinals = [struct.unpack_from("<I", blob,
                                       code_off + text_size + 4 * k)[0]
                    for k in range(nslots)]
        if any(o == 0 for o in ordinals):
            failures.append("IAT holds a zero ordinal")

        # slot k -> thunk symbol via the ELF's ABS <sym>_slot defsyms
        slot_owner = {}
        for sym, value in symbols.items():
            if sym.endswith("_slot"):
                off = value - code_base - text_size
                if off >= 0 and off % 4 == 0:
                    slot_owner[off // 4] = sym[:-len("_slot")]
        cursor = 0
        for key, count in blocks:
            table = {n: o for o, n in gb.parse_def(PROVIDER_DEFS[key])}
            for k in range(cursor, cursor + count):
                owner = slot_owner.get(k)
                if owner is None:
                    failures.append(f"IAT slot {k}: no thunk symbol")
                elif owner not in table:
                    failures.append(f"slot {k}: {owner} not in {key} def")
                elif table[owner] != ordinals[k]:
                    failures.append(f"slot {k} {owner}: IAT ordinal "
                                    f"{ordinals[k]} != {key} def ordinal "
                                    f"{table[owner]}")
            cursor += count
    print("imports " + ("PASS" if len(failures) == fail_before else "FAIL")
          + " " + " ".join(f"{k}:{c}" for k, c in blocks))

    # -- 5. provenance: FreeType engine + ECOM proxy + MMP sources ---------
    fail_before = len(failures)
    missing_engine = [s for s in FT_ENGINE_SYMBOLS if s not in symbols]
    if missing_engine:
        failures.append(f"FreeType engine symbols missing: {missing_engine}")
    impl_uid_bytes = struct.pack("<I", ECOM_IMPL_UID)
    uid_hits = blob.count(impl_uid_bytes)
    if uid_hits < 1:
        failures.append(f"ECOM implementation uid {ECOM_IMPL_UID:#x} not "
                        "present (ImplementationGroupProxy missing?)")
    mmp_sources = bft.mmp_sources(MMP)
    missing_src = [str(s) for s in mmp_sources if not s.exists()]
    if missing_src:
        failures.append(f"MMP sources missing: {missing_src[:3]}")
    print(f"provenance     {'PASS' if len(failures) == fail_before else 'FAIL'} "
          f"(mmp_sources={len(mmp_sources)} "
          f"ft_engine={len(FT_ENGINE_SYMBOLS) - len(missing_engine)}/"
          f"{len(FT_ENGINE_SYMBOLS)} "
          f"ecom_uid_hits={uid_hits})")

    print()
    if failures:
        print(f"FAIL: {len(failures)} check(s):")
        for line in failures:
            print(f"  - {line}")
        return 1
    print("PASS: genuine FREETYPE.DLL "
          f"({OUT.stat().st_size} bytes, UID2 {UID2:#x} UID3 {UID3:#x})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
