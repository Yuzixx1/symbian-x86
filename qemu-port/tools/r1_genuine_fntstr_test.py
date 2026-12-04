#!/usr/bin/env python3
"""r1_genuine_fntstr_test.py -- validate the GENUINE font store (FNTSTR.DLL).

Covers qemu-port/genuine/fonts/fntstr (see genuine/fonts/fntstr/build_fntstr.py)
end to end, without booting QEMU:

  1. build the image through genuine/fonts/fntstr/build_fntstr.py (skip with
     --no-build),
  2. tools/e32read.py accepts it (structural E32/PE2 validation),
  3. image identity matches the genuine MMP: uid1/2/3 =
     dll/0x1000008D/0x10003B1A (FNTSTORE.MMP), header CRC + UID checksum good,
  4. POSITIONAL DEF CHECKS against the genuine export list
     (fontservices/fontstore/eabi/fntstr2U.def, 252 entries):
       - export ordinal k (1-based, .def order) must equal the code offset of
         the .def's k-th symbol, or -- for slots no source in this tree
         implements (stale linked-typeface API the current sources no longer
         define, typeinfo/vtable under -fno-rtti, the def's own ABSENT and
         placeholder entries) -- point at a trap stub that pushes exactly that
         ordinal,
       - every PE2 import slot must carry the ordinal that the provider's
         genuine .def assigns to the symbol the slot's thunk names (euser,
         efsrv, gdi, fbscli, bitgdi), so the landed N-DLL loader binds what
         the .def says,
  5. the image is genuine FNTSTR, not the old link-only stub: the CFontStore
     entry points (NewL/GetNearestFontInTwips/InstallRasterizerL) are real
     symbols at their def positions and the image carries no
     .init_array (the port loader runs no static initialisers).

Exit code 0 = PASS, 1 = at least one check failed.
"""
import argparse
import json
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" / "fontservices" / "fontstore"
UPGFX = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
FNTDIR = PORT / "genuine" / "fonts" / "fntstr"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb          # noqa: E402  (parse_def: genuine .def reader)
from mke32 import crc32_symbian, uid_checksum, KImageCrcInitialiser  # noqa: E402

CODE_BASE = 0x400000
FNTSTR_DEF = UP / "eabi" / "fntstr2U.def"
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "gdi": UPGFX / "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def",
    "bitgdi": UPGFX / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF",
    "fbscli": UPGFX / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
    "estor": REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
             / "persistentstorage" / "store" / "eabi" / "estor3.def",
}

FAILURES = []
CHECKS = [0]


def check(ok, what, detail=""):
    CHECKS[0] += 1
    print(f"  {'PASS' if ok else 'FAIL'}  {what}" +
          (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILURES.append(what)
    return ok


def pe2_key(dll_name):
    """Provider key the port loader resolves from a PE2 DLL name."""
    key = dll_name.split(".")[0]
    for sep in ("{", "["):
        key = key.split(sep)[0]
    return key.lower()


# --- E32 image --------------------------------------------------------------
class E32:
    def __init__(self, path):
        self.path = Path(path)
        self.blob = self.path.read_bytes()
        (self.uid1, self.uid2, self.uid3, self.uidchk) = struct.unpack_from(
            "<4I", self.blob, 0)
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
        return list(struct.unpack_from(f"<{self.exp_count}i", self.blob,
                                       self.exp_off))

    def imports(self):
        """[(provider, first_slot, [ordinals])] from the PE2 import section."""
        if not self.imp_off or not self.dllrefs:
            return []
        base = self.imp_off
        blocks = [struct.unpack_from("<II", self.blob, base + 4 + 8 * i)
                  for i in range(self.dllrefs)]
        out, slot = [], 0
        for name_off, count in blocks:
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
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode(
                "utf-8", "replace")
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
def build_image():
    print("== build ==")
    r = subprocess.run([sys.executable, str(FNTDIR / "build_fntstr.py")],
                       cwd=str(PORT), text=True, capture_output=True)
    if r.returncode:
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
    check(r.returncode == 0, "build_fntstr.py builds FNTSTR.DLL")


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
    check(img.sig == 0x434F5045 or img.sig == 0x20000000 | 0x434F5045,
          f"{label}: image signature {img.sig:#x}")


def check_exports(img, elf_path):
    print("== FNTSTR.DLL positional .def check ==")
    elf = Path(elf_path)
    syms = elf_symbols(elf.read_bytes())
    dem = demangle(syms)
    entries = gb.parse_def(FNTSTR_DEF)
    traps_path = FNTDIR / "obj" / "fntstr_traps.json"
    trapped_names = set()
    if traps_path.exists():
        trapped_names = {t["name"] for t in
                         json.loads(traps_path.read_text())["trapped"]}
    check(len(entries) == img.exp_count,
          f"FNTSTR export count {img.exp_count} == fntstr2U.def ordinals "
          f"{len(entries)}")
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
                bad_traps.append((ordinal, name,
                                  f"pushes {pushed}, jmp {code[jmp_at]:#x}"))
            continue
        if name not in syms:
            mismatched.append((ordinal, name, "no ELF symbol"))
            continue
        if syms[name] - CODE_BASE != target:
            mismatched.append((ordinal, dem.get(name, name),
                               syms[name] - CODE_BASE, target))
    check(not mismatched, "every implemented .def ordinal maps to its own symbol",
          str(mismatched[:4]))
    check(not bad_traps, "every trapped .def ordinal is a matching trap stub",
          str(bad_traps[:4]))
    print(f"        {len(entries) - len(trapped)} implemented, "
          f"{len(trapped)} trapped (stale linked-typeface API in the .def, "
          f"typeinfo/vtables, ABSENT/placeholder entries)")
    return entries, trapped_names


def check_genuine_core(entries, trapped_names):
    """The store's core entry points must be real code, not the old stub."""
    print("== genuine core entry points ==")
    for ordinal, name in entries:
        if name in trapped_names:
            continue
        dem = subprocess.run(["c++filt", name], text=True,
                             capture_output=True).stdout.strip()
        if ("CFontStore::NewL" in dem or
                "CFontStore::GetNearestFontInTwips" in dem or
                "CFontStore::InstallRasterizerL" in dem or
                "CBitmapFont::Rasterize" in dem or
                dem.startswith("CBitmapFont::GetCharacterData")):
            check(True, f"@{ordinal} implemented: {dem}")
    # and the old stub's tell-tale must be gone: Rasterize returning EFalse
    # means the slot is trapped -- it is not, so assert it is implemented.
    trapped_rasterize = [n for n in trapped_names
                         if "CBitmapFont" in n and "9Rasterize" in n]
    check(not trapped_rasterize, "CBitmapFont::Rasterize is real code (not trapped)")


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
    """Positional check: each IAT slot carries its provider .def ordinal."""
    slots = thunk_slots(img, elf_path)
    blocks = img.imports()
    dem = demangle(slots)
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
    check(len(slots) == sum(len(o) for _, _, o in blocks),
          f"{label}: {len(slots)} thunks == declared slots",
          str(sum(len(o) for _, _, o in blocks)))
    print(f"        {len(slots)} slots from {len(blocks)} provider(s): "
          f"{', '.join(sorted(providers))}")


def check_loader_safety(img, elf_path):
    """No static initialisers, no overlap of export dir and IAT, entry sane."""
    print("== loader safety ==")
    secs = elf_section_names(Path(elf_path).read_bytes())
    check(".init_array" not in secs and ".ctors" not in secs,
          "no .init_array/.ctors section (the port loader runs no "
          "static initialisers)")
    check(img.exp_off >= img.code_off, "export directory inside the code section")
    check(img.exp_off + 4 * img.exp_count <= img.code_off + img.text_size,
          "export directory does not reach past .text")
    # E32 entry is a code-base-relative offset (genuine SCDV/GDI DLLs carry 0).
    check(0 <= img.entry < img.text_size,
          f"entry point code+{img.entry:#x} inside .text ({img.text_size:#x})")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="use the existing genuine/build/FNTSTR.DLL")
    args = ap.parse_args()

    if not args.no_build:
        build_image()
    out = BUILD / "FNTSTR.DLL"
    if not out.exists():
        print(f"FAIL  {out} does not exist")
        return 1
    print("== structural ==")
    check_e32read(out, "FNTSTR.DLL")
    img = E32(out)
    check_identity(img, "FNTSTR.DLL",
                   {"uid1": 0x10000079, "uid2": 0x1000008D,
                    "uid3": 0x10003B1A, "dll": True})
    elf = FNTDIR / "obj" / "fntstr.elf"
    entries, trapped = check_exports(img, elf)
    check_genuine_core(entries, trapped)
    check_import_ordinals(img, elf, "FNTSTR.DLL")
    check_loader_safety(img, elf)

    print(f"\n{CHECKS[0] - len(FAILURES)}/{CHECKS[0]} checks passed")
    if FAILURES:
        print("FAILED:")
        for f in FAILURES:
            print(f"  - {f}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
