#!/usr/bin/env python3
"""r1_genuine_bafl_test.py -- validate the GENUINE BAFL.DLL.

Covers qemu-port/genuine/bafl (see genuine/bafl/build_bafl.py) end to end,
without booting QEMU:

  1. build the image through genuine/bafl/build_bafl.py (skip with
     --no-build),
  2. tools/e32read.py accepts it (structural E32/PE2 validation),
  3. image identity matches the genuine MMP: uid1/2/3 =
     dll/0x1000008D/0x10003A0F (BAFL.MMP), header CRC + UID checksum good,
  4. POSITIONAL DEF CHECKS against the genuine export list
     (apputils/eabi/BAFLu.def, 475 entries):
       - export ordinal k (1-based, .def order) must equal the code offset of
         the .def's k-th symbol, or -- for slots no source in this tree
         implements (typeinfo/vtable objects under -fno-rtti, the def's own
         stale CBaBackupSessionWrapper::CloseServer entry) -- point at a trap
         stub that pushes exactly that ordinal,
       - every PE2 import slot must carry the ordinal that the provider's
         genuine .def assigns to the symbol the slot's thunk names (euser,
         efsrv, centralrepository; hal slots carry the ordinal the
         hal_halu.def comment line assigns to that symbol, spelled out in
         build_bafl.py HAL_IMPORTS),
         so the landed N-DLL loader binds what the .def says,
  5. the image is genuine BAFL, not the old stubs: the .rsc parsing and
     BaflUtils entry points (RResourceFile::OpenL, AllocReadLC,
     BaflUtils::FileExists/PathExists, CDesCArray Sort/InsertIsqL) are real
     symbols at their def positions, the genuine unicode expander
     (TUnicodeExpander from the store component, US_UCMP.CPP) is linked in,
     and the image carries no .init_array (the port loader runs no static
     initialisers),
  6. source-tree hygiene: kernelhwsrv/ and the ossrv clone that supplied the
     sources report a clean git status (source is read-only).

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
UP = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
      "lowlevellibsandfws" / "apputils")
UPSTORE = (REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
           "persistentstorage" / "store")
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
BAFLDIR = PORT / "genuine" / "bafl"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb          # noqa: E402  (parse_def: genuine .def reader)
from mke32 import crc32_symbian, uid_checksum, KImageCrcInitialiser  # noqa: E402

CODE_BASE = 0x400000
BAFL_DEF = UP / "eabi" / "BAFLu.DEF"
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
    # Genuine CENTRALREPOSITORY.DLL (genuine/centralrepo/build_centralrepo.py):
    # the CRepository client API CBaSsndStore uses.  The old
    # genuine/bafl/imports/centralrepository_stub.cpp is retired -- cenrep
    # calls are PE2 imports bound from the genuine client's .def ordinals.
    "centralrepository": (REPO / "upstream-symbian" /
                          "oss.FCL.sf.os.persistentdata" /
                          "persistentstorage" / "centralrepository" /
                          "eabi" / "CENTRALREPOSITORYU.DEF"),
}
HAL_DEF = PORT / "genuine" / "hal" / "hal_halu.def"
# hal_ordN slots: build_bafl.py maps the (Itanium-mangled) symbol to the
# ordinal whose hal_halu.def comment line carries that symbol (MSVC-mangled).
sys.path.insert(0, str(BAFLDIR))
import build_bafl as bb             # noqa: E402  (HAL_IMPORTS, trap policy)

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
    r = subprocess.run([sys.executable, str(BAFLDIR / "build_bafl.py")],
                       cwd=str(PORT), text=True, capture_output=True)
    if r.returncode:
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
    check(r.returncode == 0, "build_bafl.py builds BAFL.DLL")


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
    print("== BAFL.DLL positional .def check ==")
    elf = Path(elf_path)
    syms = elf_symbols(elf.read_bytes())
    dem = demangle(syms)
    entries = gb.parse_def(BAFL_DEF)
    traps_path = BAFLDIR / "obj" / "bafl_traps.json"
    trapped_names = set()
    if traps_path.exists():
        trapped_names = {t["name"] for t in
                         json.loads(traps_path.read_text())["trapped"]}
    check(len(entries) == img.exp_count,
          f"BAFL export count {img.exp_count} == BAFLu.def ordinals "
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
          f"{len(trapped)} trapped (stale CBaBackupSessionWrapper::CloseServer "
          f"in the .def, typeinfo/vtables)")
    return entries, trapped_names


def check_genuine_core(entries, trapped_names):
    """The .rsc parser's and BaflUtils' core entry points must be real code.

    Exported ones must sit at their .def position (covered by check_exports);
    internal helpers (RResourceFileImpl::*, TUnicodeExpander::*) need only to
    be present in the linked ELF with real (non-stub) bodies.
    """
    print("== genuine core entry points ==")
    elf_syms = elf_symbols(Path(BAFLDIR / "obj" / "bafl.elf").read_bytes())
    dem_all = demangle(elf_syms)
    exported_wanted = [
        "RResourceFile::OpenL", "RResourceFile::AllocReadLC",
        "BaflUtils::FileExists", "BaflUtils::PathExists",
        "BaflUtils::EnsurePathExistsL",
        "CBaBackupSessionWrapper::RegisterFileL",
        "CClipboard::NewForWritingLC",
        "CDesC8Array::InsertIsqL", "CDesC16Array::Sort",
    ]
    internal_wanted = [
        "RResourceFileImpl::AllocReadLC", "RResourceFileImpl::OpenL",
        "TUnicodeExpander::ExpandL", "TUnicodeExpander::FlushL",
    ]
    # exported: assert the .def ordinal slot is implemented and maps to a
    # symbol whose demangled name carries the wanted signature
    for ordinal, name in entries:
        if name in trapped_names:
            continue
        dem = subprocess.run(["c++filt", name], text=True,
                             capture_output=True).stdout.strip()
        for w in list(exported_wanted):
            if w in dem:
                check(True, f"@{ordinal} implemented: {dem}")
                exported_wanted.remove(w)
                break
    for w in exported_wanted:
        check(False, f"exported core entry point implemented: {w}")
    # internal: present as a defined ELF symbol
    for w in internal_wanted:
        hit = [s for s, d in dem_all.items() if d.startswith(w)]
        check(bool(hit), f"internal core symbol present: {w}")
    # the old bafl_stub's tell-tale must be gone: its CResourceFile::NewL /
    # RResourceReader::OpenLC left KErrNotSupported; here they are genuine.
    # (BaflUtils::IsFileInRom is an RFs import, not a BAFL body, so it proves
    # nothing about this image.)
    for w in ("CResourceFile::NewL", "RResourceReader::OpenLC",
              "BaflUtils::FolderExists"):
        hit = [s for s, d in dem_all.items() if d.startswith(w)]
        check(bool(hit), f"genuine (not bafl_stub) body present: {w}")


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
        if provider == "hal":
            # hal_halu.def names its exports hal_ordN and carries the genuine
            # mangled name in the comment; build_bafl.py HAL_IMPORTS is the
            # audited symbol -> ordinal mapping for the one HAL entry point
            # the genuine sources call.
            check(bb.HAL_IMPORTS.get(sym) == ordinal,
                  f"{label}: hal slot {index} = {dem.get(sym, sym)} -> ord "
                  f"{ordinal} matches build_bafl.py HAL_IMPORTS")
            continue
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
          f"{', '.join(sorted(set(providers) | {'hal'}))}")


def check_centralrepository_wiring(img, elf_path):
    """The cenrep substitute is retired: CRepository calls are PE2 imports.

    The genuine BAFL sources reach CenRep only from CBaSsndStore
    (BaSsndStore.cpp, system-sound store, repository 0x101F508A).  Those calls
    must now bind to the genuine CENTRALREPOSITORY.DLL through a real PE2
    import block -- not to the retired imports/centralrepository_stub.cpp,
    whose tell-tale was CRepository bodies compiled into BAFL.DLL that all
    returned KErrNotSupported.
    """
    print("== centralrepository wiring ==")
    blocks = img.imports()
    cr = [(start, ords) for provider, start, ords in blocks
          if provider == "centralrepository"]
    check(bool(cr), "BAFL.DLL declares a centralrepository PE2 import block",
          str([b[0] for b in blocks]))
    slots = thunk_slots(img, elf_path)
    elf_syms = elf_symbols(Path(elf_path).read_bytes())
    dem = demangle(slots)
    if not cr:
        return
    start, ords = cr[0]
    cr_slots = [(sym, index) for sym, (index, _) in slots.items()
                if start <= index < start + len(ords)]
    check(len(cr_slots) >= 2,
          f"centralrepository block binds {len(cr_slots)} thunk slots",
          "no CRepository thunks found")
    demangled = [dem.get(sym, sym) for sym, _ in cr_slots]
    check(all(d.startswith("CRepository::") for d in demangled),
          "every centralrepository thunk is a CRepository entry point",
          str(demangled[:6]))
    check(any("NewL" in d for d in demangled),
          "CRepository::NewL is an import (genuine client session opens)",
          str(demangled[:6]))
    # the retired stub compiled CRepository bodies INTO BAFL.DLL; none may
    # remain.  Every _ZN11CRepository* symbol in the ELF must be either an
    # import thunk (jmp *IAT-slot, caught by thunk_slots) or a linker-defined
    # <sym>_slot absolute; anything else is a leftover stub body.
    stub_bodies = sorted(
        s for s in elf_syms
        if s.startswith("_ZN11CRepository")
        and not s.endswith("_slot")
        and s not in slots)
    check(not stub_bodies, "no CRepository body is defined in BAFL.DLL "
          "(centralrepository_stub.cpp retired)", str(stub_bodies[:4]))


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
    check(0 <= img.entry < img.text_size,
          f"entry point code+{img.entry:#x} inside .text ({img.text_size:#x})")


def check_source_trees_clean():
    """kernelhwsrv/ and the ossrv clone must be untouched (read-only source)."""
    print("== source trees read-only ==")
    for repo in (KH, REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv",
                 UPSTORE, REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"):
        r = subprocess.run(["git", "status", "--porcelain"],
                           cwd=str(repo), text=True, capture_output=True)
        check(r.returncode == 0 and not r.stdout.strip(),
              f"{repo.name}: git status clean",
              r.stdout.strip()[:200])


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="use the existing genuine/build/BAFL.DLL")
    args = ap.parse_args()

    if not args.no_build:
        build_image()
    out = BUILD / "BAFL.DLL"
    if not out.exists():
        print(f"FAIL  {out} does not exist")
        return 1
    print("== structural ==")
    check_e32read(out, "BAFL.DLL")
    img = E32(out)
    check_identity(img, "BAFL.DLL",
                   {"uid1": 0x10000079, "uid2": 0x1000008D,
                    "uid3": 0x10003A0F, "dll": True})
    elf = BAFLDIR / "obj" / "bafl.elf"
    entries, trapped = check_exports(img, elf)
    check_genuine_core(entries, trapped)
    check_import_ordinals(img, elf, "BAFL.DLL")
    check_centralrepository_wiring(img, elf)
    check_loader_safety(img, elf)
    check_source_trees_clean()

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
