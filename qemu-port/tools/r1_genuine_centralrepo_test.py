#!/usr/bin/env python3
"""r1_genuine_centralrepo_test.py -- validate the GENUINE CENTRALREPOSITORY
client DLL and server EXE.

Covers qemu-port/genuine/centralrepo (see
genuine/centralrepo/build_centralrepo.py) end to end, without booting QEMU:

  1. build both images through genuine/centralrepo/build_centralrepo.py
     (skip with --no-build),
  2. tools/e32read.py accepts each (structural E32/PE2 validation),
  3. image identity matches the genuine MMPs (persistentstorage/
     centralrepository/group/):
       CENTRALREPOSITORY.DLL   uid1/2/3 = dll/0x1000008D/0x101FBC70,
                               DLL flag set,
       CENTRALREPOSITORYSRV.E32 uid1/2/3 = exe/0/0x10202BE9, DLL flag clear,
     header CRC + UID checksums good,
  4. POSITIONAL DEF CHECKS for the client against the genuine export list
     (centralrepository/eabi/CENTRALREPOSITORYU.DEF, 86 entries):
       - export ordinal k (1-based, .def order) must equal the code offset of
         the .def's k-th symbol, or -- for slots no source in this tree
         implements (typeinfo/vtable objects under -fno-rtti, and the
         .def's own ABSENT-marked placeholders: CClientRepository typeinfo,
         the command classes, CreateSemaphore, TransactionState,
         SetGetParameters) -- point at a trap stub that pushes exactly that
         ordinal,
  5. every PE2 import slot must carry the ordinal that the provider's
     genuine .def assigns to the symbol the slot's thunk names (euser for
     the client; euser/efsrv/estor for the server), so the landed N-DLL
     loader binds what the .def says,
  6. the client is genuine cenrep, not the old stub: the CRepository API
     (NewLC/NewL/Get/Set/FindL/transaction entry points) are real symbols at
     their def positions, and the image carries no .init_array (the port
     loader runs no static initialisers),
  7. the server EXE has a sane entry point (user/start.S -> app_main ->
     E32Main) and no export directory,
  8. source-tree hygiene: kernelhwsrv/ and the persistentdata clone that
     supplied the sources report a clean git status (source is read-only).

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
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
CR = UP / "persistentstorage" / "centralrepository"
CRDIR = PORT / "genuine" / "centralrepo"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb          # noqa: E402  (parse_def: genuine .def reader)
from mke32 import crc32_symbian, uid_checksum, KImageCrcInitialiser  # noqa: E402

CODE_BASE = 0x400000
CLIENT_DEF = CR / "eabi" / "CENTRALREPOSITORYU.DEF"
CLIENT_DLL = BUILD / "CENTRALREPOSITORY.DLL"
SERVER_EXE = BUILD / "CENTRALREPOSITORYSRV.E32"
CLIENT_ELF = CRDIR / "obj" / "centralrepository.elf"
SERVER_ELF = CRDIR / "obj" / "centralrepositorysrv.elf"

PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
    "estor": UP / "persistentstorage" / "store" / "eabi" / "estor3.def",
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
def build_images():
    print("== build ==")
    r = subprocess.run([sys.executable, str(CRDIR / "build_centralrepo.py")],
                       cwd=str(PORT), text=True, capture_output=True)
    if r.returncode:
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
    check(r.returncode == 0,
          "build_centralrepo.py builds CENTRALREPOSITORY.DLL + "
          "CENTRALREPOSITORYSRV.E32")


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
    """Positional: .def ordinal k -> code offset of the .def's k-th symbol,
    or a trap stub pushing exactly k."""
    print("== CENTRALREPOSITORY.DLL positional .def check ==")
    syms = elf_symbols(Path(elf_path).read_bytes())
    entries = gb.parse_def(CLIENT_DEF)
    traps_path = CRDIR / "obj" / "centralrepository_traps.json"
    trapped_names = set()
    if traps_path.exists():
        trapped_names = {t["name"] for t in
                         json.loads(traps_path.read_text())["trapped"]}
    check(len(entries) == img.exp_count,
          f"CENTRALREPOSITORY export count {img.exp_count} == "
          f"CENTRALREPOSITORYU.def ordinals {len(entries)}")
    targets = img.exports()
    code = img.code()
    mismatched, trapped, bad_traps = [], [], []
    for (ordinal, name), target in zip(entries, targets):
        if name in trapped_names:
            trapped.append((ordinal, name))
            # A trapped slot must push exactly its own ordinal, so a caller
            # panics with the .def ordinal instead of running whatever
            # follows: push $ord (68 imm32 / 6a imm8); jmp E32MissingExportTrap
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
                bad_traps.append((ordinal, name,
                                  f"not a push: {code[target]:#x}"))
                continue
            if code[jmp_at] != 0xE9 or pushed != ordinal:
                bad_traps.append((ordinal, name,
                                  f"pushes {pushed}, jmp {code[jmp_at]:#x}"))
            continue
        if name not in syms:
            mismatched.append((ordinal, name, "no ELF symbol"))
            continue
        if syms[name] - CODE_BASE != target:
            mismatched.append((ordinal, name, syms[name] - CODE_BASE, target))
    check(not mismatched,
          "every implemented .def ordinal maps to its own symbol",
          str(mismatched[:4]))
    check(not bad_traps, "every trapped .def ordinal is a matching trap stub",
          str(bad_traps[:4]))
    print(f"        {len(entries) - len(trapped)} implemented, "
          f"{len(trapped)} trapped (typeinfo/vtables under -fno-rtti and "
          f"ABSENT .def entries)")
    return entries, trapped_names


def check_genuine_core(entries, trapped_names):
    """The CRepository API must be real code at its .def position."""
    print("== genuine core entry points ==")
    dem_all = demangle(elf_symbols(Path(CLIENT_ELF).read_bytes()))
    wanted = [
        "CRepository::NewLC", "CRepository::NewL",
        "CRepository::Get(unsigned long, TDes8&",
        "CRepository::Set(unsigned long, TDesC8 const&",
        "CRepository::FindL", "CRepository::FindEqL",
        "CRepository::StartTransaction", "CRepository::CommitTransaction",
        "CRepository::NotifyRequest",
    ]
    for ordinal, name in entries:
        if name in trapped_names:
            continue
        dem = subprocess.run(["c++filt", name], text=True,
                             capture_output=True).stdout.strip()
        for w in list(wanted):
            if w in dem:
                check(True, f"@{ordinal} implemented: {dem}")
                wanted.remove(w)
                break
    for w in wanted:
        check(False, f"exported core entry point implemented: {w}")
    # the client's own session plumbing must be in the image
    for w in ("CClientRepository::NewLC", "RRepositorySession::Connect"):
        hit = [s for s, d in dem_all.items() if d.startswith(w)]
        check(bool(hit), f"internal core symbol present: {w}")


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
        if provider not in PROVIDER_DEFS:
            unknown.append((dem.get(sym, sym), provider))
            continue
        table = def_ordinals(PROVIDER_DEFS[provider])
        if table.get(sym) != ordinal:
            wrong.append((dem.get(sym, sym), provider, ordinal, table.get(sym)))
        if provider not in providers:
            providers.append(provider)
    check(not wrong, f"{label}: every IAT slot holds its provider .def ordinal",
          str(wrong[:4]))
    check(not unknown,
          f"{label}: every thunk sits inside a declared import block",
          str(unknown[:4]))
    check(len(slots) == sum(len(o) for _, _, o in blocks),
          f"{label}: {len(slots)} thunks == declared slots",
          str(sum(len(o) for _, _, o in blocks)))
    print(f"        {len(slots)} slots from {len(blocks)} provider(s): "
          f"{', '.join(providers)}")


def check_loader_safety(img, elf_path, label, want_exports):
    """No static initialisers, no overlap of export dir and IAT, entry sane."""
    print(f"== {label} loader safety ==")
    secs = elf_section_names(Path(elf_path).read_bytes())
    check(".init_array" not in secs and ".ctors" not in secs,
          "no .init_array/.ctors section (the port loader runs no "
          "static initialisers)")
    if img.exp_count:
        check(img.exp_off >= img.code_off,
              "export directory inside the code section")
        check(img.exp_off + 4 * img.exp_count <= img.code_off + img.text_size,
              "export directory does not reach past .text")
    check(0 <= img.entry < img.text_size,
          f"entry point code+{img.entry:#x} inside .text ({img.text_size:#x})")
    check((img.exp_count > 0) == want_exports,
          f"{label}: export directory {'present' if want_exports else 'absent'}")


def check_server_genuine():
    """The server is the genuine cenrepsrv: E32Main and the server session
    classes are linked in, with the port's entry trampoline only gluing them."""
    print("== genuine server core ==")
    syms = elf_symbols(Path(SERVER_ELF).read_bytes())
    dem_all = demangle(syms)
    for w in ("E32Main", "CServerRepository::OpenL",
              "TServerResources::InitialiseL",
              "CServerSession::NewSubSessionL",
              "CIniFileIn::NewLC"):
        hit = [s for s, d in dem_all.items() if d.startswith(w)]
        check(bool(hit), f"server symbol present: {w}")
    # the entry trampoline must reach E32Main: app_main calls E32Main
    app_main = [s for s, d in dem_all.items() if d == "app_main"]
    check(bool(app_main), "port entry trampoline present: app_main")


def check_source_trees_clean():
    """kernelhwsrv/ and the persistentdata clone must be untouched."""
    print("== source trees read-only ==")
    for repo in (KH, UP):
        r = subprocess.run(["git", "status", "--porcelain"],
                           cwd=str(repo), text=True, capture_output=True)
        check(r.returncode == 0 and not r.stdout.strip(),
              f"{repo.name}: git status clean",
              r.stdout.strip()[:200])


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="use the existing genuine/build images")
    args = ap.parse_args()

    if not args.no_build:
        build_images()
    for out in (CLIENT_DLL, SERVER_EXE):
        if not out.exists():
            print(f"FAIL  {out} does not exist")
            return 1

    print("== structural ==")
    check_e32read(CLIENT_DLL, "CENTRALREPOSITORY.DLL")
    check_e32read(SERVER_EXE, "CENTRALREPOSITORYSRV.E32")

    cli = E32(CLIENT_DLL)
    check_identity(cli, "CENTRALREPOSITORY.DLL",
                   {"uid1": 0x10000079, "uid2": 0x1000008D,
                    "uid3": 0x101FBC70, "dll": True})
    entries, trapped = check_exports(cli, CLIENT_ELF)
    check_genuine_core(entries, trapped)
    check_import_ordinals(cli, CLIENT_ELF, "CENTRALREPOSITORY.DLL")
    check_loader_safety(cli, CLIENT_ELF, "CENTRALREPOSITORY.DLL", True)

    srv = E32(SERVER_EXE)
    check_identity(srv, "CENTRALREPOSITORYSRV.E32",
                   {"uid1": 0x1000007A, "uid2": 0, "uid3": 0x10202BE9,
                    "dll": False})
    check_import_ordinals(srv, SERVER_ELF, "CENTRALREPOSITORYSRV.E32")
    check_loader_safety(srv, SERVER_ELF, "CENTRALREPOSITORYSRV.E32", False)
    check_server_genuine()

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
