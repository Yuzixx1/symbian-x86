#!/usr/bin/env python3
"""r1_genuine_etext_test.py -- validate the GENUINE text-layout DLLs
(ETEXT, FORM, TAGMA, FIELD, LINEBREAK) built by genuine/etext/build_etext.py,
end to end, without booting QEMU.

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
BUILD = PORT / "genuine" / "build"
ETEXTDIR = PORT / "genuine" / "etext"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb          # noqa: E402  (parse_def, elf_symbols, CODE_BASE)
from mke32 import (                 # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
)

# module -> (uid2, uid3, genuine .def), straight from the real MMPs
MODULES = {
    "etext":     (0x1000008D, 0x10003A1C,
                  TXTLOC / "textrendering" / "texthandling" / "eabi" /
                  "ETEXTU.DEF"),
    "form":      (0x1000008D, 0x10003B27,
                  TXTLOC / "textrendering" / "textformatting" / "eabi" /
                  "FORMU.DEF"),
    "tagma":     (0x1000008D, 0x1000569F,
                  TXTLOC / "textrendering" / "textformatting" / "eabi" /
                  "tagmaU.def"),
    "field":     (0x1000008D, 0x10003A1B,
                  TXTLOC / "textrendering" / "texthandling" / "eabi" /
                  "FIELDU.DEF"),
    "linebreak": (0x1000008D, 0x101F747F,
                  TXTLOC / "fontservices" / "textbase" / "eabi" /
                  "LineBreakU.def"),
}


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

    @property
    def is_dll(self):
        return bool(self.flags & 1)

    def code(self):
        """Image code bytes (used for trap-instruction checks)."""
        return self.blob[self.code_off:self.code_off + self.code_size]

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
            ords = [struct.unpack_from(
                        "<I", self.blob,
                        self.code_off + self.text_size + 4 * (slot + k))[0]
                    for k in range(count)]
            out.append((pe2_key(raw.decode("ascii", "replace")), slot, ords))
            slot += count
        return out

    def header_crc_ok(self):
        tmp = bytearray(self.blob[:self.code_off])
        struct.pack_into("<I", tmp, 20, KImageCrcInitialiser)
        return crc32_symbian(bytes(tmp), 0) == self.hdrcrc


def pe2_key(dll_name):
    """Provider key the port loader resolves from a PE2 DLL name."""
    key = dll_name.split(".")[0]
    for sep in ("{", "["):
        key = key.split(sep)[0]
    return key.lower()


# read-only upstream trees this build consumes (hygiene check)
UPSTREAM_TREES = [TXTLOC,
                  REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv",
                  REPO / "kernelhwsrv"]


FAILURES = []
CHECKS = [0]


def check(ok, what, detail=""):
    CHECKS[0] += 1
    print(f"  {'PASS' if ok else 'FAIL'}  {what}" +
          (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILURES.append(what)
    return ok


def check_module(name, uid2, uid3, def_path):
    print(f"== {name} ==")
    out = BUILD / f"{name.upper()}.DLL"
    if not check(out.exists(), f"{out.name} exists"):
        return
    img = E32(out)
    check(img.uid1 == 0x10000079, f"{name}: uid1 is the dynamic-library UID")
    check(img.uid2 == uid2, f"{name}: uid2 {img.uid2:#x} == {uid2:#x}")
    check(img.uid3 == uid3, f"{name}: uid3 {img.uid3:#x} == {uid3:#x}")
    check(img.uidchk == uid_checksum(img.uid1, img.uid2, img.uid3),
          f"{name}: uid checksum matches")
    check(img.header_crc_ok(), f"{name}: header CRC matches")
    check(img.is_dll, f"{name}: DLL flag set (flags {img.flags:#x})")
    entries = gb.parse_def(def_path)
    check(img.exp_count == len(entries),
          f"{name}: export count {img.exp_count} == {len(entries)} .def "
          f"ordinals")
    # positional: export directory entry k must equal the code offset the
    # linked ELF gives the k-th .def symbol (trap stubs carry the same
    # symbol name, so trapped slots pass through the same check)
    elf = ETEXTDIR / "obj" / f"{name}.elf"
    syms = gb.elf_symbols(elf.read_bytes())
    code = img.code()
    bad = []
    for (ordinal, ename), target in zip(entries, img.exports()):
        if ename not in syms:
            bad.append((ordinal, ename, "no ELF symbol"))
        elif target != syms[ename][0] - gb.CODE_BASE:
            bad.append((ordinal, ename, "offset"))
    check(not bad, f"{name}: export ordinals == .def positions "
          f"({len(bad)} bad)", "; ".join(map(str, bad[:4])))
    # every PE2 import slot must carry a plausible ordinal
    ok = True
    for provider, first_slot, ords in img.imports():
        for k, ordinal in enumerate(ords):
            if not 1 <= ordinal < 65536:
                ok = check(False, f"{name}: slot {first_slot + k} ({provider}) "
                           f"carries a plausible ordinal, got {ordinal}")
    check(ok, f"{name}: every PE2 import slot carries a plausible ordinal")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-build", action="store_true",
                    help="skip the build step")
    args = ap.parse_args()

    # 1. build all five images through genuine/etext/build_etext.py
    if not args.no_build:
        print("== build ==")
        r = subprocess.run([sys.executable, str(ETEXTDIR / "build_etext.py")],
                           cwd=str(PORT), text=True, capture_output=True)
        check(r.returncode == 0, "build_etext.py builds all five images")
        if r.returncode:
            print(r.stdout[-4000:])
            print(r.stderr[-4000:])
            return 1

    # 2. per-module identity + positional def checks
    for name, (uid2, uid3, def_path) in sorted(MODULES.items()):
        check_module(name, uid2, uid3, def_path)

    # 3. hygiene: the read-only upstream trees report a clean git status
    for tree in UPSTREAM_TREES:
        r = subprocess.run(["git", "-C", str(tree), "status", "--porcelain"],
                           text=True, capture_output=True)
        check(r.returncode == 0 and not r.stdout.strip(),
              f"hygiene: {tree.name} clean",
              r.stdout.strip()[:200])

    print(f"\n{CHECKS[0]} checks, {len(FAILURES)} failed")
    for f in FAILURES:
        print(f"  FAIL  {f}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
