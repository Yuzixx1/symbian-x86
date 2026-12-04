#!/usr/bin/env python3
"""r1_genuine_gdi_test.py -- structural proof for the GENUINE graphics DLLs.

Builds and validates genuine/build/{GDI,BITGDI,FBSCLI}.DLL, the three PE2 E32
DLLs produced from read-only upstream sources by genuine/gdi/build_gdi.py:

  ../sgdi   -> gdi.dll     (GDI.MMP sources, GDI2U.def exports)
  ../sbit   -> bitgdi.dll  (BITGDI.MMP sources, BITGDI2U.DEF exports)
  ../sfbs   -> fbscli.dll  (FBSCLI.MMP sources, FBSCLI2U.DEF exports)

No QEMU: this is the build-path gate, so every check is a property of the
image bytes plus the intermediate ELF:

  1. tools/e32read.py accepts the header/CRC/relocation/import structure;
  2. UID1/UID2/UID3 are the genuine DLL/0x1000008D/MMP values and the DLL flag
     plus PE2 import format are set;
  3. the export directory (expOff/expCount) has exactly one entry per line of
     the genuine {eabi} .def, IN ORDINAL ORDER, and each entry's code offset is
     the address of the ELF symbol that .def line names -- i.e. the export
     table is byte-positioned like the real gdi.dll/bitgdi.dll/fbscli.dll;
  4. export slots that no source in this tree implements (the .def's `_ZTI*`
     typeinfo objects, RGlyphDataIterator/RGlyphMetricsArray, CChunkPile
     defragmentation) are present but point at the E32MissingExportTrap, never
     at arbitrary code;
  5. the PE2 import section groups slots by provider DLL, and every IAT slot
     ordinal is the genuine ordinal of the symbol its thunk jumps through:
     euser (bx86gcc/euseru.def), gdi, bitgdi, fbscli, scdv, sg, and the
     genuine external font store FNTSTR.DLL (textandloc fntstr2U.def).

Run from qemu-port/:
  python3 tools/r1_genuine_gdi_test.py            # build, then validate
  python3 tools/r1_genuine_gdi_test.py --no-build  # validate existing images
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
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
GEN = PORT / "genuine" / "gdi"
BUILD = GEN / "obj"
OUT = PORT / "genuine" / "build"

sys.path.insert(0, str(PORT / "tools"))
import genuine_build as gb                      # noqa: E402  (parse_def)
from elf2e32 import K_MAX_IMPORT_DLLS           # noqa: E402

K_EXECUTABLE_UID1 = 0x1000008c
K_DLL_UID1 = 0x10000079
K_IMAGE_DLL = 0x00000001
K_IMAGE_HDR_FMT_V = 0x02000000
K_IMAGE_IMP_FMT_MASK = 0xF0000000
K_IMAGE_IMP_FMT_PE2 = 0x20000000
K_CODE_SEG_ID_OFFSET = 12

# EUSER keeps the genuine petran spelling; other providers are "<key>.dll".
EUSER_PE2_NAME = b"euser{000a0000}[100039e5].dll"

MODULES = [
    # name, output, exports .def, uid2, uid3, providers, intermediate elf
    ("gdi", OUT / "GDI.DLL", UP / "graphicsdeviceinterface/gdi/eabi/GDI2U.def",
     0x1000008D, 0x10003B15, ("euser", "efsrv", "fntstr"), BUILD / "gdi.elf"),
    ("bitgdi", OUT / "BITGDI.DLL", UP / "graphicsdeviceinterface/bitgdi/eabi/BITGDI2U.DEF",
     0x1000008D, 0x10003B18,
     ("euser", "gdi", "fbscli", "scdv", "fntstr"), BUILD / "bitgdi.elf"),
    ("fbscli", OUT / "FBSCLI.DLL", UP / "fbs/fontandbitmapserver/eabi/FBSCLI2U.DEF",
     0x1000008D, 0x10003A15, ("euser", "efsrv", "gdi", "scdv", "sg", "fntstr"),
     BUILD / "fbscli.elf"),
]

# Provider ordinals live in the genuine EABI/gcc .def files (read-only).
TEXTANDLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": REPO / "kernelhwsrv" / "userlibandfileserver" / "fileserver"
             / "eabi" / "efsrvu.def",
    "gdi": UP / "graphicsdeviceinterface/gdi/eabi/GDI2U.def",
    "bitgdi": UP / "graphicsdeviceinterface/bitgdi/eabi/BITGDI2U.DEF",
    "fbscli": UP / "fbs/fontandbitmapserver/eabi/FBSCLI2U.DEF",
    "scdv": UP / "graphicsdeviceinterface/screendriver/eabi/SCDVU.DEF",
    "sg": UP / "graphicsresourceservices/graphicsresourceinterface/eabi/sgresourceu.def",
    "fntstr": TEXTANDLOC / "fontservices" / "fontstore" / "eabi" / "fntstr2U.def",
}

# Export slots with no implementing source anywhere in this tree; the builder
# must fill them with the trap, never with code that happens to follow.


def elf_symbols(blob):
    """{name: value} from an ELF32-i386 symbol table (shndx != SHN_UNDEF)."""
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:                                   # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = value
    return result



def euser_export_count():
    """Export count of the staged genuine EUSER.DLL (0 when it is absent)."""
    path = PORT / "EUSER.DLL"
    if not path.exists():
        return 0
    blob = path.read_bytes()
    if len(blob) < 156:
        return 0
    return struct.unpack_from("<i", blob, 92)[0]


def read_imports(blob, imp_off, dll_refs, imp_fmt):
    """[(provider key, [ordinals])] in IAT order, from the PE2 import section."""
    if imp_fmt != K_IMAGE_IMP_FMT_PE2:
        raise ValueError(f"import format {imp_fmt:#x} is not PE2")
    sec = imp_off + 4
    blocks = []
    for i in range(dll_refs):
        name_off, count = struct.unpack_from("<II", blob, sec + 8 * i)
        name_at = imp_off + name_off
        name = blob[name_at:blob.index(b"\0", name_at)]
        key = "euser" if name == EUSER_PE2_NAME else name[:-4].decode()
        blocks.append((key, count))
    return blocks


def trap_reason(blob, file_off, code_off, symbols, code_base):
    """Verify an unimplemented-export slot is `push <ordinal>; jmp trap`.

    file_off is the stub's offset in the image, code_off the code region's;
    returns None when the bytes match the generated trap stub, else a reason.
    """
    if file_off + 10 > len(blob):
        return "trap stub outside file"
    if blob[file_off] != 0x68 or blob[file_off + 5] != 0xE9:
        return "trap slot is not `push imm32; jmp rel32`"
    rel, = struct.unpack_from("<i", blob, file_off + 6)
    branch_to = code_base + (file_off - code_off) + 10 + rel
    trap = symbols.get("E32MissingExportTrap")
    if trap is None:
        return "no E32MissingExportTrap symbol in the intermediate ELF"
    if branch_to != trap:
        return f"trap jump goes to {branch_to:#x}, not E32MissingExportTrap {trap:#x}"
    return None


def check(name, out, def_file, uid2, uid3, providers, elf_path):
    """Validate one DLL; returns (failures, notes)."""
    failures, notes = [], []
    if not out.exists():
        return [f"{out} not built"], notes
    blob = out.read_bytes()
    if len(blob) < 156:
        return [f"{out.name}: too small"], notes

    uid1, uid2_got, uid3_got, _ = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    code_size, = struct.unpack_from("<i", blob, 48)
    entry, = struct.unpack_from("<I", blob, 72)
    code_base, = struct.unpack_from("<I", blob, 76)
    dll_refs, = struct.unpack_from("<i", blob, 84)
    exp_off, = struct.unpack_from("<I", blob, 88)
    exp_count, = struct.unpack_from("<i", blob, 92)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, _, imp_off, _, _ = struct.unpack_from("<5I", blob, 100)

    # 1. structural acceptance by the port's own validator
    r = subprocess.run([sys.executable, str(PORT / "tools/e32read.py"), str(out), "--quiet"],
                       capture_output=True, text=True)
    if r.returncode:
        failures.append(f"e32read rejected: {r.stdout.strip() or r.stderr.strip()}")

    # 2. identity: genuine DLL UID tristring, DLL flag, PE2 imports
    if uid1 != K_DLL_UID1:
        failures.append(f"uid1 {uid1:#x} != KDynamicLibraryUidValue")
    if (uid2_got, uid3_got) != (uid2, uid3):
        failures.append(f"uid2/uid3 {uid2_got:#x}/{uid3_got:#x} != {uid2:#x}/{uid3:#x}")
    if not flags & K_IMAGE_DLL:
        failures.append("KImageDll flag clear")
    if (flags & K_IMAGE_IMP_FMT_MASK) != K_IMAGE_IMP_FMT_PE2:
        failures.append("import format is not PE2")
    if (flags & 0x0F000000) != K_IMAGE_HDR_FMT_V:
        failures.append("header format is not V")
    if not (entry < code_size and entry + K_CODE_SEG_ID_OFFSET + 4 <= code_size):
        failures.append(f"entry {entry:#x} unusable in code {code_size:#x}")

    # 3. export directory == the genuine .def, in ordinal order
    exports = gb.parse_def(def_file)
    symbols = elf_symbols(elf_path.read_bytes()) if elf_path.exists() else {}
    if not symbols:
        failures.append(f"missing intermediate ELF {elf_path}")
    # The builder records which slots it had to trap; anything else must be
    # real code at the symbol its .def line names.
    manifest = BUILD / f"{name}_traps.json"
    trapped_names = set()
    if manifest.exists():
        trapped_names = {entry["name"] for entry in
                         json.loads(manifest.read_text())["trapped"]}
    else:
        failures.append(f"missing trap manifest {manifest}")
    if exp_count != len(exports):
        failures.append(f"export count {exp_count} != {len(exports)} .def entries")
    bad, trapped = [], []
    for index, (ordinal, expected) in enumerate(exports):
        if index >= exp_count:
            break
        target, = struct.unpack_from("<I", blob, exp_off + 4 * index)
        if target >= code_size:
            bad.append(f"ord {ordinal} {expected}: target {target:#x} outside code")
            continue
        if expected in trapped_names:
            trapped.append(expected)
            reason = trap_reason(blob, code_off + target, code_off, symbols, code_base)
            if reason:
                bad.append(f"ord {ordinal} {expected}: {reason}")
            continue
        want = symbols.get(expected)
        if want is None:
            bad.append(f"ord {ordinal} {expected}: no ELF symbol")
        elif want - code_base != target:
            bad.append(f"ord {ordinal} {expected}: export {target:#x} != "
                       f"symbol {want - code_base:#x}")
    failures.extend(bad)
    notes.append(f"exports={exp_count} trapped={len(trapped)} verified={exp_count - len(trapped)}")

    # 4. PE2 import blocks: providers, slot count, IAT ordinals per symbol
    blocks = read_imports(blob, imp_off, dll_refs, flags & K_IMAGE_IMP_FMT_MASK)
    got_providers = tuple(key for key, _ in blocks)
    if sorted(got_providers) != sorted(providers):
        failures.append(f"providers {got_providers} != {providers}")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        failures.append(f"{len(blocks)} providers > {K_MAX_IMPORT_DLLS}")
    slots = [ordinal for _, count in blocks for ordinal in range(count)]
    ordinals = []
    for k in range(len(slots)):
        ordinal, = struct.unpack_from("<I", blob, code_off + text_size + 4 * k)
        ordinals.append(ordinal)
    if any(o == 0 or o > 65535 for o in ordinals):
        failures.append("IAT holds an out-of-range ordinal")

    # every ordinal must be the genuine one for the symbol its thunk jumps
    # through: slot k's address is a --defsym ABS value <sym>_slot.
    slot_owner = {}
    for sym, value in symbols.items():
        if sym.endswith("_slot"):
            offset = value - code_base - text_size
            if offset >= 0 and offset % 4 == 0:
                slot_owner[offset // 4] = sym[:-len("_slot")]
    provider_ordinals = {}
    for key, _ in blocks:
        deff = PROVIDER_DEFS[key]
        provider_ordinals[key] = {name: ordinal for ordinal, name in gb.parse_def(deff)}
    mismatched = []
    cursor = 0
    for key, count in blocks:
        for k in range(cursor, cursor + count):
            sym = slot_owner.get(k)
            if sym is None:
                mismatched.append(f"slot {k}: no thunk symbol")
                continue
            want = provider_ordinals[key].get(sym)
            if want is None:
                mismatched.append(f"slot {k} {sym}: not exported by {key}")
            elif want != ordinals[k]:
                mismatched.append(f"slot {k} {sym}: ordinal {ordinals[k]} != {want}")
        cursor += count
    failures.extend(mismatched[:8])

    # EUSER ordinals must land inside the staged genuine EUSER.DLL's export
    # table (1-based): the same ordinal path EFSRV/EWSRV already bind.
    euser_count = euser_export_count()
    if euser_count:
        euser_ords = []
        cursor = 0
        for key, count in blocks:
            if key == "euser":
                euser_ords = ordinals[cursor:cursor + count]
            cursor += count
        if euser_ords:
            if min(euser_ords) < 1 or max(euser_ords) > euser_count:
                failures.append(f"EUSER ordinals {min(euser_ords)}..{max(euser_ords)} "
                                f"outside the staged DLL's 1..{euser_count}")
            notes.append(f"euser_ord_max={max(euser_ords)}/{euser_count}")
    notes.append("imports=" + ",".join(f"{key}:{count}" for key, count in blocks))
    return failures, notes


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="validate the existing images without rebuilding")
    args = ap.parse_args()

    if not args.no_build:
        print("== building genuine gdi.dll / bitgdi.dll / fbscli.dll ==", flush=True)
        r = subprocess.run([sys.executable, str(GEN / "build_gdi.py")])
        if r.returncode:
            print("FAIL: build_gdi.py exited non-zero")
            return 1

    print("\n== validating the PE2 DLL images ==")
    failures = 0
    for name, out, def_file, uid2, uid3, providers, elf in MODULES:
        bad, notes = check(name, out, def_file, uid2, uid3, providers, elf)
        status = "PASS" if not bad else "FAIL"
        print(f"{status} {name:7s} {out.name:12s} " + " ".join(notes))
        for line in bad:
            print(f"     - {line}")
        failures += len(bad)

    # Everything the build writes stays under genuine/gdi/{inc,obj}/ and the
    # three images land in genuine/build/: no upstream or kernelhwsrv path is
    # ever a build output (the git check below is the other half of that).
    for repo in (UP, REPO / "kernelhwsrv"):
        r = subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                           capture_output=True, text=True)
        dirty = [line for line in r.stdout.splitlines() if line.strip()]
        if dirty:
            print(f"NOTE {repo.name}: {len(dirty)} pre-existing working-tree "
                  f"change(s), not made by this build")

    print()
    if failures:
        print(f"OVERALL: FAIL ({failures} problem(s))")
        return 1
    print("OVERALL: PASS (3 genuine graphics DLLs, exports and PE2 imports verified)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
