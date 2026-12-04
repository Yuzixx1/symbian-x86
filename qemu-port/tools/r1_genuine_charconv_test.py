#!/usr/bin/env python3
"""r1_genuine_charconv_test.py -- validate the GENUINE CHARCONV.DLL built by
genuine/charconv/build_charconv.py, end to end, without booting QEMU.

The image is built from the unmodified charconv.mmp source set
(upstream-symbian/oss.FCL.sf.os.textandloc/charconvfw/charconv_fw) with its
exports positionally bound to eabi/charcou.def -- the .def the genuine
ETEXT.DLL imports CCnvCharacterSetConverter through.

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
CHARCONVDIR = PORT / "genuine" / "charconv"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
DEF_PATH = TXTLOC / "charconvfw" / "charconv_fw" / "eabi" / "charcou.def"

# straight from charconv.mmp: TARGET charconv.dll, UID 0x1000008d 0x10003b11
UID2, UID3 = 0x1000008D, 0x10003B11

# the six charcou.def ordinals the genuine ETEXT.DLL imports (its PE2
# charconv.dll import block); every one must be a real, untrapped export
ETEXT_CHARCONV_ORDINALS = [14, 16, 20, 28, 33, 36]

sys.path.insert(0, str(PORT / "tools"))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb          # noqa: E402  (parse_def, elf_symbols, CODE_BASE)
from mke32 import (                 # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
)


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
UPSTREAM_TREES = [TXTLOC, REPO / "kernelhwsrv"]

FAILURES = []
CHECKS = [0]


def check(ok, what, detail=""):
    CHECKS[0] += 1
    print(f"  {'PASS' if ok else 'FAIL'}  {what}" +
          (f"  [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILURES.append(what)
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-build", action="store_true",
                    help="skip the build step")
    args = ap.parse_args()

    # 1. build CHARCONV.DLL through genuine/charconv/build_charconv.py
    if not args.no_build:
        print("== build ==")
        r = subprocess.run(
            [sys.executable, str(CHARCONVDIR / "build_charconv.py")],
            cwd=str(PORT), text=True, capture_output=True)
        check(r.returncode == 0, "build_charconv.py builds CHARCONV.DLL")
        if r.returncode:
            print(r.stdout[-4000:])
            print(r.stderr[-4000:])
            return 1

    print("== charconv ==")
    out = BUILD / "CHARCONV.DLL"
    if not check(out.exists(), f"{out} exists"):
        return 1
    img = E32(out)

    # 2. identity: UIDs, checksum, header CRC, DLL flag -- the genuine E32
    #    API shape of charconv.mmp
    check(img.uid1 == 0x10000079, "uid1 is the dynamic-library UID")
    check(img.uid2 == UID2, f"uid2 {img.uid2:#x} == {UID2:#x}")
    check(img.uid3 == UID3, f"uid3 {img.uid3:#x} == {UID3:#x}")
    check(img.uidchk == uid_checksum(img.uid1, img.uid2, img.uid3),
          "uid checksum matches")
    check(img.header_crc_ok(), "header CRC matches")
    check(img.is_dll, f"DLL flag set (flags {img.flags:#x})")

    # 3. e32read acceptance (the same gate every port image passes)
    r = subprocess.run([sys.executable, str(PORT / "tools" / "e32read.py"),
                        str(out)], text=True, capture_output=True)
    check(r.returncode == 0, "e32read.py accepts the image", r.stdout[-300:])

    # 4. positional exports: export directory entry k must equal the code
    #    offset the linked ELF gives the k-th charcou.def symbol (trap stubs
    #    carry the same symbol name, so trapped slots pass through the same
    #    check) -- this is what makes ETEXT's by-ordinal imports bind right
    entries = gb.parse_def(DEF_PATH)
    check(img.exp_count == len(entries),
          f"export count {img.exp_count} == {len(entries)} charcou.def "
          f"ordinals")
    elf = CHARCONVDIR / "obj" / "charconv.elf"
    syms = gb.elf_symbols(elf.read_bytes())
    bad = []
    for (ordinal, ename), target in zip(entries, img.exports()):
        if ename not in syms:
            bad.append((ordinal, ename, "no ELF symbol"))
        elif target != syms[ename][0] - gb.CODE_BASE:
            bad.append((ordinal, ename, "offset"))
    check(not bad, f"export ordinals == charcou.def positions ({len(bad)} bad)",
          "; ".join(map(str, bad[:4])))

    # 5. trapped slots: only the 6 ABSENT spares (ord 42..47) plus ordinal 40
    #    (_ZTI25CCnvCharacterSetConverter, unemittable without RTTI; the
    #    staged EUSER.DLL exports no gcc typeinfo).  Ordinal 41, the genuine
    #    CCnvCharacterSetConverter vtable, must NOT be among them.
    trapjson = CHARCONVDIR / "obj" / "charconv_traps.json"
    trapped = {t["ordinal"]: t["name"] for t in
               json.loads(trapjson.read_text())["trapped"]}
    check(sorted(trapped) == [40, 42, 43, 44, 45, 46, 47],
          "trapped slots are exactly ordinals 40,42..47",
          str(sorted(trapped)))
    ztv = entries[41 - 1][1]
    check(ztv == "_ZTV25CCnvCharacterSetConverter" and
          ztv not in trapped.values(),
          "ordinal 41 exports the genuine CCnv vtable (not trapped)")

    # 6. the consumer contract: every charcou.def ordinal the genuine
    #    ETEXT.DLL imports must exist, be in range, and be untrapped
    by_ord = dict(entries)
    inrange = all(1 <= o <= len(entries) for o in ETEXT_CHARCONV_ORDINALS)
    check(inrange, "ETEXT charconv import ordinals within charcou.def range",
          str(ETEXT_CHARCONV_ORDINALS))
    untrapped = all(o not in trapped for o in ETEXT_CHARCONV_ORDINALS)
    check(untrapped, "no ETEXT charconv import ordinal is a trapped slot",
          str([o for o in ETEXT_CHARCONV_ORDINALS if o in trapped]))

    # 7. PE2 import blocks: euser/efsrv/ecom only, plausible ordinals
    blocks = img.imports()
    check([b[0] for b in blocks] == ["euser", "efsrv", "ecom"],
          "import blocks are euser/efsrv/ecom in resolution order",
          str([b[0] for b in blocks]))
    ok = True
    for provider, first_slot, ords in blocks:
        for k, ordinal in enumerate(ords):
            if not 1 <= ordinal < 65536:
                ok = check(False, f"slot {first_slot + k} ({provider}) "
                           f"carries a plausible ordinal, got {ordinal}")
    check(ok, "every PE2 import slot carries a plausible ordinal")

    # 8. hygiene: the read-only upstream trees report a clean git status
    for tree in UPSTREAM_TREES:
        r = subprocess.run(["git", "-C", str(tree), "status", "--porcelain"],
                           text=True, capture_output=True)
        check(r.returncode == 0 and not r.stdout.strip(),
              f"hygiene: {tree.name} clean", r.stdout.strip()[:200])

    print(f"\n{CHECKS[0]} checks, {len(FAILURES)} failed")
    for f in FAILURES:
        print(f"  FAIL  {f}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
