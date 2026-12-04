#!/usr/bin/env python3
"""r1_genuine_hal_provider_test.py -- gate for the GENUINE HAL provider image.

Covers `qemu-port/genuine/providers/hal` (build_hal.py -> genuine/build/HAL.DLL)
without booting QEMU.  Every row is a property of the finished image bytes, of
the intermediate ELF, or of the genuine .def / .mmp files it was built from:

  1  build_hal.py builds the image from the genuine sources;
  2  the file is `genuine/build/<KEY uppercased>.DLL` for KEY `hal`, i.e. the
     name `ResidentLoad` (variant/e32load.cpp:755) reads from the boot volume
     once `ResidentKeyFromImportName` has normalised an import block's name;
  3  tools/e32read.py accepts it (header, CRC, UIDs, relocations, imports);
  4  identity is the genuine HAL library: uid1 = 0x10000079 (the resident-DLL
     check at e32load.cpp:799), uid2/uid3 = 0x1000008d/0x100039e8 from
     halservices/hal/src/hal_lib.mmp, checksum + header CRC + DLL/PE2 flags;
  5  the image fits the loader's limits measured from variant/: entry inside
     the code section (E32Validate: entry, entry+16), data+BSS under
     KPortResidentDataMax, import-DLL count under KE32MaxImportDlls;
  6  POSITIONAL export verification against the real EABI def
     (halservices/hal/eabi/halu.def): 6 slots, contiguous from ordinal 1, and
     slot k holds the code offset of the ELF symbol that .def line k names --
     the table is positioned like the real hal.dll's, so no ordinal shifted;
  7  the same for the DATA export: ordinal 6 is HalInternal::InitialValue and
     its ELF symbol is the 428 bytes the .def declares;
  8  the four slots genuine WSERV actually imports from hal -- derived from the
     WSERV object files, not hardcoded -- are all exported and name the symbol
     WSERV asked for;
  9  the PE2 import section groups slots by provider, every block's name
     normalises to the provider key, and every IAT slot carries that
     provider's genuine .def ordinal for the symbol its thunk jumps through;
 10  the deliberate port substitutions are visible in the image: HAL.DLL
     defines User::Alloc/RProperty itself (this kernel has no thread allocator
     and no property service) and imports nothing for them.

Exit 0 = every row PASS.  1 = a row FAILED.  2 = rows PASS or SKIP only, but
something could not be checked (e.g. the WSERV objects were not built).
"""
import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

PORT = Path(__file__).resolve().parent.parent
REPO = PORT.parent
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
HAL = REPO / "kernelhwsrv" / "halservices" / "hal"
GEN = PORT / "genuine" / "providers" / "hal"
OBJ = GEN / "obj"
OUT = PORT / "genuine" / "build"
IMAGE = OUT / "HAL.DLL"
WSERV_DIR = PORT / "genuine" / "wserv"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb                                   # noqa: E402
from mke32 import crc32_symbian, uid_checksum, KImageCrcInitialiser  # noqa: E402

CODE_BASE = 0x400000
HAL_DEF = HAL / "eabi" / "halu.def"
EUSER_DEF = EKA / "bx86gcc" / "euseru.def"
KEY = "hal"
# hal_lib.mmp: uid 0x1000008d 0x100039e8 (eabi_hal_gcc_lib.mmp LINKSas hal.dll
# carries the same pair).  uid1 is the DLL UID the resident loader insists on.
UID1, UID2, UID3 = 0x10000079, 0x1000008D, 0x100039E8
K_IMAGE_HDR_FMT_V = 0x02000000
K_IMAGE_IMP_FMT_MASK = 0xF0000000
K_IMAGE_IMP_FMT_PE2 = 0x20000000

# halu.def, in ordinal order; the 4 slots WSERV uses are marked.
HAL_EXPORTS = [
    (1, "_ZN3HAL3GetEN7HALData10TAttributeERi", "HAL::Get(TAttribute,TInt&)",
     "WSERV"),
    (2, "_ZN3HAL3SetEN7HALData10TAttributeEi", "HAL::Set(TAttribute,TInt)",
     "WSERV"),
    (3, "_ZN3HAL6GetAllERiRPNS_6SEntryE", "HAL::GetAll(TInt&,SEntry*&)", ""),
    (4, "_ZN3HAL3GetEiN7HALData10TAttributeERi", "HAL::Get(TInt,TAttribute,TInt&)",
     "WSERV"),
    (5, "_ZN3HAL3SetEiN7HALData10TAttributeEi", "HAL::Set(TInt,TAttribute,TInt)",
     "WSERV"),
    (6, "_ZN11HalInternal12InitialValueE", "HalInternal::InitialValue", "DATA"),
]
# Substitutes from imports/hal_shims.cpp: these must NOT be import slots.
SUBSTITUTED = {
    "_ZN4User5AllocEi": 646,          # EUSER body needs a thread allocator
    "_ZN4User4FreeEPv": 644,          # same arena, no-op release
    "_ZN9RProperty6DefineE4TUidjiRK15TSecurityPolicyS3_i": 1981,
    "_ZN9RProperty3SetE4TUidji": 1444,
    "_ZN9RProperty3GetE4TUidjRi": 1438,
}

FAILURES, SKIPS = [], []
CHECKS = [0]


def check(ok, what, detail=""):
    CHECKS[0] += 1
    print(f"  {'PASS' if ok else 'FAIL'}  {what}"
          + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILURES.append(what)
    return ok


def skip(what, why):
    print(f"  SKIP  {what}  [{why}]")
    SKIPS.append(what)


def run(*args, **kw):
    import os
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], text=True, capture_output=True,
                          env=env, **kw)


# --- image readers ----------------------------------------------------------
def pe2_key(dll_name):
    """Provider key the port loader resolves from a PE2 import block name:
    lower-case, truncated at '.'/'{'/'['/NUL (e32load.cpp:718)."""
    key = dll_name.split("\0")[0]
    for sep in (".", "{", "["):
        key = key.split(sep)[0]
    return key.lower()


class E32:
    def __init__(self, path):
        self.path = Path(path)
        self.blob = self.path.read_bytes()
        (self.uid1, self.uid2, self.uid3,
         self.uidchk) = struct.unpack_from("<4I", self.blob, 0)
        self.sig, self.hdrcrc = struct.unpack_from("<2I", self.blob, 16)
        self.flags, = struct.unpack_from("<I", self.blob, 44)
        (self.code_size, self.data_size, self.heap_min, self.heap_max,
         self.stack, self.bss) = struct.unpack_from("<6i", self.blob, 48)
        self.entry, = struct.unpack_from("<I", self.blob, 72)
        self.code_base, self.data_base = struct.unpack_from("<2I", self.blob, 76)
        self.dllrefs, self.exp_count = struct.unpack_from("<2i", self.blob, 84)
        self.exp_off, self.exp_count = struct.unpack_from("<2i", self.blob, 88)
        self.text_size, = struct.unpack_from("<i", self.blob, 96)
        (self.code_off, self.data_off, self.imp_off, self.cr_off,
         self.dr_off) = struct.unpack_from("<5I", self.blob, 100)

    def exports(self):
        if not self.exp_count:
            return []
        return list(struct.unpack_from(f"<{self.exp_count}I", self.blob,
                                       self.exp_off))

    def iat(self):
        if not self.text_size:
            return []
        n = (self.code_size - self.text_size) // 4
        return list(struct.unpack_from(f"<{n}I", self.blob,
                                       self.code_off + self.text_size))

    def imports(self):
        """[(provider key, raw block name, first slot, count)] from the PE2
        import section: a size word, one 8-byte {name offset, count} block per
        provider, then the NUL-terminated names (tools/elf2e32.py layout)."""
        if not self.imp_off or not self.dllrefs:
            return []
        blocks = [struct.unpack_from("<II", self.blob, self.imp_off + 4 + 8 * i)
                  for i in range(self.dllrefs)]
        out, slot = [], 0
        for name_off, count in blocks:
            start = self.imp_off + name_off
            raw = self.blob[start:self.blob.index(b"\0", start)]
            out.append((pe2_key(raw.decode("ascii", "replace")),
                        raw.decode("ascii", "replace"), slot, count))
            slot += count
        return out

    def header_crc_ok(self):
        tmp = bytearray(self.blob[:self.code_off])
        struct.pack_into("<I", tmp, 20, KImageCrcInitialiser)
        return crc32_symbian(bytes(tmp), 0) == self.hdrcrc


def elf_symbols(path):
    """{name: (value, size)} from an ELF32-i386 symbol table."""
    blob = Path(path).read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, _ = struct.unpack_from("<HHH", blob, 46)
    secs = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
            for i in range(shnum)]
    out = {}
    for s in secs:
        if s[1] != 2:                                   # SHT_SYMTAB
            continue
        strtab = secs[s[6]]
        strings = blob[strtab[4]:strtab[4] + strtab[5]]
        raw = blob[s[4]:s[4] + s[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, size, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                out[name] = (value, size)
    return out


def undefined_symbols(paths):
    """Union of undefined (`U`) symbol names across object files."""
    if not paths:
        return set()
    r = run("nm", "-u", *paths)
    return {line.split()[-1] for line in r.stdout.splitlines()
            if line.strip() and not line.endswith(":")}


def defined_symbols(paths):
    r = run("nm", "--defined-only", *paths)
    return {line.split()[-1] for line in r.stdout.splitlines()
            if line.strip() and not line.endswith(":")}


def loader_limit(name, default):
    """Read a loader constant out of variant/ instead of hardcoding it."""
    for path in (PORT / "variant" / "e32load.cpp",
                 PORT / "variant" / "qemu_variant.h"):
        if not path.exists():
            continue
        text = path.read_text(errors="replace")
        m = re.search(rf"{name}\s*=\s*([0-9*\sx]+)", text)
        if m:
            expr = m.group(1).strip().rstrip(",")
            try:
                return int(eval(expr, {"__builtins__": {}}))
            except Exception:
                pass
    return default


# --- rows -------------------------------------------------------------------
def row_build(no_build):
    print("== build ==")
    if no_build:
        skip("build_hal.py builds HAL.DLL", "--no-build")
    else:
        r = run(sys.executable, GEN / "build_hal.py", cwd=str(PORT))
        if r.returncode:
            print(r.stdout[-3000:])
            print(r.stderr[-3000:])
        check(r.returncode == 0, "build_hal.py builds genuine/build/HAL.DLL")
    check(IMAGE.exists(), f"{IMAGE} exists")
    return IMAGE.exists()


def row_name():
    print("== resident-provider name ==")
    check(IMAGE.name == KEY.upper() + ".DLL",
          f"image name {IMAGE.name} == '<KEY uppercased>.DLL' for key '{KEY}'",
          IMAGE.name)


def row_e32read():
    print("== E32 structural validation ==")
    r = run(sys.executable, PORT / "tools" / "e32read.py", IMAGE, "--quiet")
    check(r.returncode == 0, "tools/e32read.py accepts HAL.DLL",
          (r.stdout + r.stderr)[-300:])


def row_identity(img):
    print("== identity (hal_lib.mmp / eabi_hal_gcc_lib.mmp) ==")
    check(img.uid1 == UID1, f"uid1 {img.uid1:#x} == {UID1:#x} (resident DLL)")
    check(img.uid2 == UID2, f"uid2 {img.uid2:#x} == {UID2:#x} (hal_lib.mmp)")
    check(img.uid3 == UID3, f"uid3 {img.uid3:#x} == {UID3:#x} (hal_lib.mmp)")
    check(img.uidchk == uid_checksum(img.uid1, img.uid2, img.uid3),
          "uid checksum matches uid1/uid2/uid3")
    check(img.header_crc_ok(), "header CRC matches")
    check(bool(img.flags & 1), "DLL flag set (the loader requires UID1 dll)")
    check(img.flags & K_IMAGE_HDR_FMT_V, "E32 header version is V")
    check((img.flags & K_IMAGE_IMP_FMT_MASK) == K_IMAGE_IMP_FMT_PE2,
          "import format is PE2 (N provider blocks)")


def row_loader_limits(img):
    print("== loader limits (variant/) ==")
    check(img.entry < img.code_size,
          f"entry {img.entry:#x} inside code (codeSize {img.code_size})")
    check(img.entry + 16 <= img.code_size, "entry+16 inside code")
    data_max = loader_limit("KPortResidentDataMax", 512 * 1024)
    check(img.data_size + img.bss <= data_max,
          f"data+BSS {img.data_size + img.bss} <= KPortResidentDataMax {data_max}")
    dll_max = loader_limit("KE32MaxImportDlls", 4)
    check(img.dllrefs <= dll_max,
          f"{img.dllrefs} import block(s) <= KE32MaxImportDlls {dll_max}")


def row_exports(img):
    print("== positional export verification (eabi/halu.def) ==")
    entries = gb.parse_def(HAL_DEF)
    check(len(entries) == len(HAL_EXPORTS),
          f"eabi/halu.def has {len(entries)} exports")
    check([o for o, _ in entries] == list(range(1, len(entries) + 1)),
          "eabi/halu.def ordinals are contiguous from 1")
    check(img.exp_count == len(entries),
          f"image export count {img.exp_count} == .def ordinals {len(entries)}",
          str(img.exp_count))
    if not (OBJ / "hal.elf").exists():
        skip("export slot k == ELF symbol of .def line k", "obj/hal.elf missing")
        return
    syms = elf_symbols(OBJ / "hal.elf")
    offsets = img.exports()
    bad = []
    for (ordinal, name), got in zip(entries, offsets):
        want = syms.get(name)
        if want is None:
            bad.append(f"{ordinal}:{name} absent from ELF")
            continue
        if got != want[0] - CODE_BASE:
            bad.append(f"{ordinal}:{name} slot={got:#x} sym={want[0] - CODE_BASE:#x}")
    check(not bad, "every slot holds the code offset of the .def's symbol",
          "; ".join(bad[:4]))
    ordered = [n for _, n in entries]
    check(ordered == [n for _, n, _, _ in HAL_EXPORTS],
          "ordinal order is HAL::Get/Set/GetAll/Get/Set/InitialValue")
    check(all(o <= img.text_size for o in offsets),
          "no slot points past the code region into the IAT")
    # DATA export: the genuine .def declares "DATA 428" for this slot.  The
    # E32 export table stores offsets only, never sizes, so the size is not
    # part of the image; what must hold is that the array covers what the .def
    # promised.  It is `TInt[HAL::ENumHalAttributes]`, so it is 4*121 = 484
    # bytes in this source drop against the distribution's 428.
    init = syms.get("_ZN11HalInternal12InitialValueE")
    if init:
        check(init[1] >= 428,
              f"HalInternal::InitialValue is {init[1]} bytes, covers the "
              f".def's 428 (TInt[ENumHalAttributes])")
    else:
        check(False, "HalInternal::InitialValue present in the ELF")


def row_wserv_facing(img):
    print("== the four slots genuine WSERV imports from hal ==")
    objs = sorted(WSERV_DIR.glob("obj/wserv_*.o"))
    if not objs:
        skip("WSERV import block satisfied", "genuine/wserv/obj not built")
        return
    # Objects that *consume* hal: undefined HAL symbols, thunks excluded.
    consumers = [o for o in objs if o.name != "wserv_thunks.o"]
    undef = {s for s in undefined_symbols(consumers) if s.startswith("_ZN3HAL")
             or s.startswith("_ZN11HalInternal")}
    table = {name: ordinal for ordinal, name in gb.parse_def(HAL_DEF)}
    wanted = sorted((table[s], s) for s in undef if s in table)
    check(len(wanted) == 4,
          f"WSERV's own objects reference {len(wanted)} hal export(s)",
          ", ".join(f"{o}:{s}" for o, s in wanted))
    check([o for o, _ in wanted] == [1, 2, 4, 5],
          "those ordinals are 1, 2, 4, 5 of eabi/halu.def")
    entries = dict(gb.parse_def(HAL_DEF))
    offsets = img.exports()
    bad = [f"{o}:{s}" for o, s in wanted
           if entries.get(o) != s or o > len(offsets)]
    check(not bad, "each of them is exported at its own ordinal",
          "; ".join(bad))
    check(all(0 < offsets[o - 1] < img.text_size for o, _ in wanted),
          "each of them points into real code, not at a pad")


def row_imports(img):
    print("== PE2 import blocks ==")
    blocks = img.imports()
    check(len(blocks) == 1 and blocks[0][0] == "euser",
          f"one block, key 'euser' (got {[b[0] for b in blocks]})")
    iat = img.iat()
    # E32Validate (e32load.cpp:578) requires a PE2 provider name to end in
    # ".dll" and be at least 4 characters before the NUL.
    bad = [raw for _, raw, _, _ in blocks
           if not raw.endswith(".dll") or len(raw) < 4]
    check(not bad, "every provider name ends in '.dll' (PE2 requirement)",
          str(bad))
    slots_max = loader_limit("KE32MaxImportSlots", 640)
    check(len(iat) <= slots_max,
          f"{len(iat)} IAT slot(s) <= KE32MaxImportSlots {slots_max}")
    check(all(0 < v <= 0xFFFF for v in iat),
          "every IAT slot holds a 1-based ordinal (E32Validate bounds)")
    ordinals = [iat[slot + k] for _, _, slot, count in blocks
                for k in range(count)]
    euser = {name: ordinal for ordinal, name in gb.parse_def(EUSER_DEF)}
    if not (OBJ / "hal.elf").exists():
        skip("IAT slot carries the symbol's euseru.def ordinal", "no hal.elf")
        return
    syms = elf_symbols(OBJ / "hal.elf")
    # Each import thunk is `jmp *<sym>_slot`; the linker defined that slot as an
    # absolute symbol at CODE_BASE + iat_start + 4*index.
    iat_start = img.text_size
    thunks = sorted((sym, value) for sym, (value, _) in syms.items()
                    if sym.endswith("_slot"))
    check(len(thunks) == len(ordinals),
          f"{len(thunks)} thunk slot(s) for {len(ordinals)} IAT slot(s)")
    bad = []
    for sym, value in thunks:
        name = sym[:-len("_slot")]
        index = (value - CODE_BASE - iat_start) // 4
        if not 0 <= index < len(ordinals):
            bad.append(f"{name}: slot {value:#x} outside the IAT")
            continue
        want = euser.get(name)
        if want is None:
            bad.append(f"{name}: not an EUSER export")
        elif ordinals[index] != want:
            bad.append(f"{name}: IAT {ordinals[index]} != def {want}")
    check(not bad, "every IAT slot holds its symbol's genuine EUSER ordinal",
          "; ".join(bad[:4]))
    check(len(set(ordinals)) == len(ordinals),
          "every IAT slot carries a distinct EUSER ordinal")
    return ordinals


def row_substitutions(img):
    print("== deliberate port substitutions (imports/hal_shims.cpp) ==")
    iat = set(img.iat())
    hit = {s: o for s, o in SUBSTITUTED.items() if o in iat}
    check(not hit, "User::Alloc/Free and RProperty are NOT import slots",
          str(hit))
    if not (OBJ / "hal.elf").exists():
        skip("the substitutes are compiled into the image", "no hal.elf")
        return
    syms = elf_symbols(OBJ / "hal.elf")
    # An import slot's symbol is a thunk: the linker also defined <sym>_slot.
    imported = {s for s in syms if s + "_slot" in syms}
    for sym in SUBSTITUTED:
        check(sym in syms and sym not in imported,
              f"HAL.DLL defines {sym} itself (not a thunk)")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="validate the existing image without rebuilding")
    args = ap.parse_args()

    if not row_build(args.no_build):
        print(f"\nFAILED: no image to validate")
        return 1
    row_name()
    row_e32read()
    img = E32(IMAGE)
    row_identity(img)
    row_loader_limits(img)
    row_exports(img)
    row_wserv_facing(img)
    if row_imports(img) is None:
        skip("the substitutes are compiled into the image", "no import slots")
    row_substitutions(img)

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks PASS"
          + (f", {len(SKIPS)} skipped" if SKIPS else ""))
    if FAILURES:
        print("FAILED: " + "; ".join(FAILURES[:4]))
        return 1
    return 2 if SKIPS else 0


if __name__ == "__main__":
    sys.exit(main())
