#!/usr/bin/env python3
"""r1_genuine_fbs_test.py -- validate the GENUINE FBSERV.E32 + SCDV.DLL build.

Covers qemu-port/genuine/fbs (see genuine/fbs/build_fbs.py) end to end, without
booting QEMU:

  1. build both images through genuine/fbs/build_fbs.py (skip with --no-build),
  2. tools/e32read.py accepts both (structural E32/PE2 validation),
  3. image identity matches the genuine MMPs: FBSERV uid1/2/3 =
     exe/0x1000008C/0x10003A16 with EPOCSTACKSIZE 16384 and EPOCHEAPSIZE
     0x10000..0x400000; SCDV uid1/2/3 = dll/0x10003B19/0x100001EC,
  4. POSITIONAL DEF CHECKS against the genuine export lists:
       - SCDV: export ordinal k (1-based, .def order) must equal the code offset
         of the .def's k-th symbol, or -- for slots no source in this tree
         implements (the .def's ABSENT typeinfo/vtable entries) -- point at a
         trap stub that pushes exactly that ordinal,
       - both images: every PE2 import slot must carry the ordinal that the
         provider's genuine .def assigns to the symbol the slot's thunk
         names, so the landed N-DLL loader binds what the .def says;
         providers include FNTSTR.DLL, the genuine font store (textandloc
         fntstr2U.def) wired in as the external provider in place of the
         retired in-tree substitute,
  5. the VBE-LFB adaptation is what provides the screen driver's HAL, i.e.
     HAL::Get/Set are *defined in* SCDV.DLL (not imported from a HAL.DLL that
     does not exist) and no .init_array sneaks in (the port loader runs no
     static initialisers),
  6. FBSERV carries no export directory (variant/e32load.cpp:490 rejects EXE
     exports) and enters at its own _start.

Exit code 0 = PASS, 1 = at least one check failed.
"""
import argparse
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
FBSDIR = PORT / "genuine" / "fbs"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb          # noqa: E402  (parse_def: genuine .def reader)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (loader import-DLL ceiling)
from mke32 import crc32_symbian, uid_checksum, KImageCrcInitialiser  # noqa: E402

CODE_BASE = 0x400000
SCDV_DEF = UP / "graphicsdeviceinterface" / "screendriver" / "eabi" / "SCDVU.DEF"
EUSER_DEF = EKA / "bx86gcc" / "euseru.def"
PROVIDER_DEFS = {
    "euser": EUSER_DEF,
    "gdi": UP / "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def",
    "bitgdi": UP / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF",
    "fbscli": UP / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF",
    "sg": UP / "graphicsresourceservices" / "graphicsresourceinterface" / "eabi"
          / "sgresourceu.def",
    "scdv": SCDV_DEF,
    # The genuine file-server client FBSERV's font path binds (build_fbs.py
    # PROVIDER_DEFS "efsrv").  The eabi def is the ordinal order every genuine
    # builder in this port uses; bx86/efsrvu.def is MSVC-mangled and matches no
    # gcc symbol at all.
    "efsrv": REPO / "kernelhwsrv" / "userlibandfileserver" / "fileserver"
             / "eabi" / "efsrvu.def",
    # FNTSTR.DLL: the genuine font store (built by genuine/fonts/fntstr),
    # wired in as the external font-store provider in place of the retired
    # in-tree substitute.
    "fntstr": REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
              / "fontservices" / "fontstore" / "eabi" / "fntstr2U.def",
}

FAILURES = []
CHECKS = [0]


def pe2_key(dll_name):
    """Provider key the port loader resolves from a PE2 DLL name.

    variant/e32load.cpp matches the leading token before '.', '{' or '[', so
    EUSER's genuine petran spelling "euser{000a0000}[100039e5].dll" keys as
    "euser" and every other block's "<key>.dll" as its bare key.
    """
    key = dll_name.split(".")[0]
    for sep in ("{", "["):
        key = key.split(sep)[0]
    return key.lower()


def check(ok, what, detail=""):
    CHECKS[0] += 1
    print(f"  {'PASS' if ok else 'FAIL'}  {what}" + (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILURES.append(what)
    return ok


# --- E32 image --------------------------------------------------------------
class E32:
    def __init__(self, path):
        self.path = Path(path)
        self.blob = self.path.read_bytes()
        (self.uid1, self.uid2, self.uid3, self.uidchk) = struct.unpack_from("<4I", self.blob, 0)
        self.sig, self.hdrcrc = struct.unpack_from("<2I", self.blob, 16)
        self.flags, = struct.unpack_from("<I", self.blob, 44)
        (self.code_size, self.data_size, self.heap_min, self.heap_max,
         self.stack, self.bss) = struct.unpack_from("<6i", self.blob, 48)
        self.entry, = struct.unpack_from("<I", self.blob, 72)
        self.code_base, self.data_base = struct.unpack_from("<2I", self.blob, 76)
        self.dllrefs, = struct.unpack_from("<i", self.blob, 84)
        self.exp_off, self.exp_count = struct.unpack_from("<2i", self.blob, 88)
        self.text_size, = struct.unpack_from("<i", self.blob, 96)
        (self.code_off, self.data_off, self.imp_off, self.cr_off,
         self.dr_off) = struct.unpack_from("<5I", self.blob, 100)

    @property
    def is_dll(self):
        return bool(self.flags & 1)

    def exports(self):
        if not self.exp_count:
            return []
        return list(struct.unpack_from(f"<{self.exp_count}i", self.blob, self.exp_off))

    def imports(self):
        """[(provider, first_slot, [ordinals])] from the PE2 import section."""
        if not self.imp_off or not self.dllrefs:
            return []
        base = self.imp_off
        blocks = [struct.unpack_from("<II", self.blob, base + 4 + 8 * i)
                  for i in range(self.dllrefs)]
        out, slot = [], 0
        for name_off, count in blocks:
            # Name offsets count from the section start (the size word), per
            # tools/elf2e32.py build_import_section.
            start = base + name_off
            raw = self.blob[start:self.blob.index(b"\0", start)]
            out.append((pe2_key(raw.decode("ascii", "replace")), slot,
                        [struct.unpack_from("<I", self.blob,
                                            self.code_off + self.text_size
                                            + 4 * (slot + k))[0]
                         for k in range(count)]))
            slot += count
        return out

    def code(self):
        return self.blob[self.code_off:self.code_off + self.code_size]

    def header_crc_ok(self):
        tmp = bytearray(self.blob[:self.code_off])
        struct.pack_into("<I", tmp, 20, KImageCrcInitialiser)
        return crc32_symbian(bytes(tmp), 0) == self.hdrcrc


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", blob, 46)
    secs = [struct.unpack_from("<10I", blob, e_shoff + i * shentsize)
            for i in range(shnum)]
    out = {}
    for s in secs:
        if s[1] != 2:                        # SHT_SYMTAB
            continue
        strtab = secs[s[6]]
        strings = blob[strtab[4]:strtab[4] + strtab[5]]
        raw = blob[s[4]:s[4] + s[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                out[name] = value
    return out


def elf_section_names(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", blob, 46)
    secs = [struct.unpack_from("<10I", blob, e_shoff + i * shentsize)
            for i in range(shnum)]
    strtab = secs[shstrndx]
    strings = blob[strtab[4]:strtab[4] + strtab[5]]
    return [strings[s[0]:].split(b"\0", 1)[0].decode() for s in secs]


def def_ordinals(path):
    """mangled name -> 1-based ordinal, straight from a genuine .def."""
    return {name: ordinal for ordinal, name in gb.parse_def(path)}


def demangle(symbols):
    """{symbol: demangled} via c++filt (used only for readable failures)."""
    names = list(symbols)
    if not names:
        return {}
    r = subprocess.run(["c++filt"], input="\n".join(names), text=True,
                       capture_output=True)
    return dict(zip(names, r.stdout.splitlines()))


# --- checks -----------------------------------------------------------------
def build_images(keep_going):
    print("== build ==")
    cmd = [sys.executable, str(FBSDIR / "build_fbs.py")]
    if keep_going:
        cmd.append("--keep-going")
    r = subprocess.run(cmd, cwd=str(PORT), text=True, capture_output=True)
    if r.returncode:
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
    check(r.returncode == 0, "build_fbs.py builds FBSERV.E32 + SCDV.DLL")


def check_e32read(path, label):
    r = subprocess.run([sys.executable, str(PORT / "tools" / "e32read.py"),
                        str(path), "--quiet"], text=True, capture_output=True)
    check(r.returncode == 0, f"{label}: tools/e32read.py accepts the image",
          (r.stdout + r.stderr)[-300:])


def check_identity(img, label, want):
    check(img.uid1 == want["uid1"], f"{label}: uid1 {img.uid1:#x} == {want['uid1']:#x}")
    check(img.uid2 == want["uid2"], f"{label}: uid2 {img.uid2:#x} == {want['uid2']:#x}")
    check(img.uid3 == want["uid3"], f"{label}: uid3 {img.uid3:#x} == {want['uid3']:#x}")
    check(img.uidchk == uid_checksum(img.uid1, img.uid2, img.uid3),
          f"{label}: uid checksum matches")
    check(img.header_crc_ok(), f"{label}: header CRC matches")
    check(img.is_dll == want["dll"], f"{label}: DLL flag == {want['dll']}")


def check_scdv_exports():
    print("== SCDV.DLL positional .def check ==")
    img = E32(BUILD / "SCDV.DLL")
    elf = FBSDIR / "obj" / "scdv.elf"
    syms = elf_symbols(elf.read_bytes())
    dem = demangle(syms)
    entries = gb.parse_def(SCDV_DEF)
    # The build records which genuine export slots no source in this tree
    # implements; those are trap stubs, everything else must be real code.
    traps_path = FBSDIR / "obj" / "scdv_traps.json"
    trapped_names = set()
    if traps_path.exists():
        import json
        trapped_names = {t["name"] for t in
                         json.loads(traps_path.read_text())["trapped"]}
    check(len(entries) == img.exp_count,
          f"SCDV export count {img.exp_count} == SCDVU.DEF ordinals {len(entries)}")
    targets = img.exports()
    code = img.code()
    mismatched, trapped, bad_traps = [], [], []
    for (ordinal, name), target in zip(entries, targets):
        if name in trapped_names:
            trapped.append((ordinal, name))
            # A trapped slot must push exactly its own ordinal, so a caller
            # panics with the .def ordinal instead of running whatever follows:
            #   push $ord     -> 68 imm32, or the short 6a imm8 form
            #   jmp E32MissingExportTrap -> e9 rel32
            if target + 10 > len(code):
                bad_traps.append((ordinal, name, "target outside code"))
                continue
            if code[target] == 0x68:
                pushed, = struct.unpack_from("<I", code, target + 1)
                jmp_at = target + 5
            elif code[target] == 0x6A:
                pushed = code[target + 1]
                jmp_at = target + 2
            else:
                bad_traps.append((ordinal, name, f"not a push: {code[target]:#x}"))
                continue
            if code[jmp_at] != 0xE9 or pushed != ordinal:
                bad_traps.append((ordinal, name, f"pushes {pushed}, jmp {code[jmp_at]:#x}"))
            continue
        if name not in syms:
            mismatched.append((ordinal, name, "no ELF symbol"))
            continue
        if syms[name] - CODE_BASE != target:
            mismatched.append((ordinal, dem.get(name, name), syms[name] - CODE_BASE,
                               target))
    check(not mismatched, "every implemented .def ordinal maps to its own symbol",
          str(mismatched[:4]))
    check(not bad_traps, "every trapped .def ordinal is a matching trap stub",
          str(bad_traps[:4]))
    print(f"        {len(entries) - len(trapped)} implemented, "
          f"{len(trapped)} trapped (typeinfo/vtable slots with no source here)")


def thunk_slots(img, elf_path):
    """{symbol: (slot_index, slot_file_offset)} for every PE2 import thunk."""
    syms = elf_symbols(Path(elf_path).read_bytes())
    code = img.code()
    iat = img.text_size
    out = {}
    for sym, value in syms.items():
        off = value - CODE_BASE
        if off < 0 or off + 6 > len(code):
            continue
        if code[off] != 0xFF or code[off + 1] != 0x25:      # jmp *abs32
            continue
        addr, = struct.unpack_from("<I", code, off + 2)
        rel = addr - CODE_BASE - iat
        if rel < 0 or rel % 4:
            continue
        out[sym] = (rel // 4, iat + rel)
    return out


def check_import_ordinals(img, elf_path, label):
    """Positional check: each IAT slot carries its provider .def's ordinal."""
    slots = thunk_slots(img, elf_path)
    blocks = img.imports()
    dem = demangle(slots)
    by_name = {}
    for provider, start, ordinals in blocks:
        for k, ordinal in enumerate(ordinals):
            by_name[(provider, start + k)] = ordinal
    wrong, unknown, providers = [], [], []
    for sym, (index, slot_off) in slots.items():
        want = None
        for provider, start, ordinals in blocks:
            if start <= index < start + len(ordinals):
                want = (provider, ordinals[index - start])
                break
        if want is None:
            unknown.append(dem.get(sym, sym))
            continue
        provider, ordinal = want
        table = def_ordinals(PROVIDER_DEFS[provider])
        if table.get(sym) != ordinal:
            wrong.append((dem.get(sym, sym), provider, ordinal, table.get(sym)))
        if provider not in providers:
            providers.append(provider)
    check(not wrong, f"{label}: every IAT slot holds its provider .def ordinal",
          str(wrong[:4]))
    check(not unknown, f"{label}: every thunk sits inside a declared import block",
          str(unknown[:4]))
    print(f"        {len(slots)} slots from {len(blocks)} provider(s): "
          f"{', '.join(sorted(providers))}")


def check_vbe_adaptation():
    print("== VBE-LFB screen-driver adaptation ==")
    img = E32(BUILD / "SCDV.DLL")
    elf = FBSDIR / "obj" / "scdv.elf"
    blob = elf.read_bytes()
    syms = elf_symbols(blob)
    for sym in ("_ZN3HAL3GetEN7HALData10TAttributeERi",
                "_ZN3HAL3SetEN7HALData10TAttributeEi"):
        check(sym in syms, f"HAL accessor provided by the port glue ({sym[:22]}...)")
    sections = elf_section_names(blob)
    check(".init_array" not in sections and ".ctors" not in sections,
          "no static-initialiser section (port loader runs none)")
    glue = (FBSDIR / "vbe" / "scdv_vbe.cpp").read_text()
    for attr in ("EDisplayMemoryAddress", "EDisplayOffsetToFirstPixel",
                 "EDisplayOffsetBetweenLines", "EDisplayXPixels",
                 "EDisplayYPixels", "EDisplayBitsPerPixel", "EDisplayNumModes"):
        check(attr in glue, f"glue answers HALData::{attr} from the VBE LFB")
    check("display_lfb" in (PORT / "variant" / "qemu_display.cpp").read_text()
          and "UserSvr::ScreenInfo" in glue,
          "glue reaches the LFB through the port's ScreenInfo bridge")
    halo = [p for p, _, _ in img.imports() if p in ("hal", "scdv", "fbserv")]
    check(not halo, "SCDV imports from no HAL/self provider", str(halo))


def check_fbserv():
    print("== FBSERV.E32 ==")
    img = E32(BUILD / "FBSERV.E32")
    check(img.exp_count == 0,
          "no export directory (variant/e32load.cpp:490 rejects EXE exports)")
    check(img.exp_off == 0, "export offset cleared")
    check(img.stack == 16384, f"EPOCSTACKSIZE 16384 (got {img.stack})")
    check(img.heap_min == 0x10000 and img.heap_max == 0x400000,
          f"EPOCHEAPSIZE 0x10000..0x400000 (got {img.heap_min:#x}..{img.heap_max:#x})")
    check(img.entry == 0, f"entry point is the port _start (offset {img.entry})")
    check(img.dllrefs <= K_MAX_IMPORT_DLLS,
          f"provider blocks {img.dllrefs} <= KE32MaxImportDlls({K_MAX_IMPORT_DLLS})")
    syms = elf_symbols((FBSDIR / "obj" / "fbserv.elf").read_bytes())
    check("_start" in syms and "_Z7E32Mainv" in syms,
          "image contains _start and the genuine E32Main")
    check(".init_array" not in elf_section_names((FBSDIR / "obj" / "fbserv.elf").read_bytes()),
          "no static-initialiser section (port loader runs none)")
    providers = [p for p, _, _ in img.imports()]
    print(f"        providers: {', '.join(providers)}")
    # FBSCLI's font store is now the genuine FNTSTR.DLL, wired in as an
    # external provider; the trap table records exactly which genuine export
    # slots remain unimplemented in the built images.
    traps = FBSDIR / "obj" / "scdv_traps.json"
    check(traps.exists(), "SCDV trap table recorded for review")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="validate the existing images without rebuilding")
    args = ap.parse_args()

    if not args.no_build:
        build_images(keep_going=True)
    print("== e32read (structural) ==")
    for name in ("SCDV.DLL", "FBSERV.E32"):
        path = BUILD / name
        if not check(path.exists(), f"{name} exists"):
            print(f"\nRESULT: FAIL ({len(FAILURES)} check(s)); {CHECKS[0]} run")
            return 1
        check_e32read(path, name)

    print("== genuine image identity ==")
    check_identity(E32(BUILD / "SCDV.DLL"), "SCDV.DLL",
                   {"uid1": 0x10000079, "uid2": 0x10003B19, "uid3": 0x100001EC,
                    "dll": True})
    check_identity(E32(BUILD / "FBSERV.E32"), "FBSERV.E32",
                   {"uid1": 0x1000007A, "uid2": 0x1000008C, "uid3": 0x10003A16,
                    "dll": False})

    check_scdv_exports()
    print("== PE2 import binding (positional .def check) ==")
    check_import_ordinals(E32(BUILD / "SCDV.DLL"), FBSDIR / "obj" / "scdv.elf",
                          "SCDV.DLL")
    check_import_ordinals(E32(BUILD / "FBSERV.E32"), FBSDIR / "obj" / "fbserv.elf",
                          "FBSERV.E32")
    check_vbe_adaptation()
    check_fbserv()

    print(f"\nRESULT: {'PASS' if not FAILURES else 'FAIL'} "
          f"({CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks)")
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
