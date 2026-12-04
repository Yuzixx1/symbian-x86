#!/usr/bin/env python3
"""Portable check for the N-DLL PE2 import sections in genuine E32 images.

Validates that both packers emit the same multi-provider import section, that
e32read.py reads each block's name/key/ordinals correctly, that legacy single
provider images stay byte-compatible, and that malformed blocks are rejected.
No QEMU, no kernel boot, no build changes.
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile

PORT = os.path.dirname(os.path.abspath(__file__)) + "/.."
PORT = os.path.abspath(PORT)
sys.path.insert(0, PORT + "/tools")
sys.path.insert(0, PORT + "/genuine")

from mke32 import KImageCrcInitialiser, crc32_symbian  # noqa: E402

E32READ = PORT + "/tools/e32read.py"
ELF2E32 = PORT + "/tools/elf2e32.py"
PACK_MULTI = PORT + "/genuine/pack_multi.py"
IMPORTS = "euser:915,1547;gdi:12"
IAT = 0x8000
BASE = 0x400000

ASM = """\t.text
\t.globl _start
_start:
\tmovl $euser_fn_a, %eax
\tcall *%eax
\tmovl $euser_fn_b, %eax
\tcall *%eax
\tmovl $gdi_fn, %eax
\tcall *%eax
\txorl %eax, %eax
\tret
"""


def run(argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, cwd=PORT, **kw)


def read_blocks(path):
    """Return [(key, [ordinals])] using the PE2 layout e32load.cpp walks."""
    blob = open(path, "rb").read()
    (dll_refs,) = struct.unpack_from("<i", blob, 84)
    (text_size,) = struct.unpack_from("<i", blob, 96)
    (code_off, _data_off, imp_off) = struct.unpack_from("<3I", blob, 100)
    (isize,) = struct.unpack_from("<I", blob, imp_off)
    blocks_end = 4 + 8 * dll_refs
    total, out = 0, []
    for b in range(dll_refs):
        blk = imp_off + 4 + 8 * b
        (name_off, count) = struct.unpack_from("<Ii", blob, blk)
        assert 1 <= count and total + count <= 512, "bad import count"
        assert name_off >= blocks_end, "name inside block table"
        nm = imp_off + name_off
        assert nm < imp_off + 4 + isize, "name outside section"
        name = blob[nm:blob.index(b"\0", nm) + 1]
        assert name.rstrip(b"\0").endswith(b".dll"), "provider name is not a DLL"
        key = b""
        for c in name:
            if c in b".{[\0":
                break
            key += bytes([c + 32 if 65 <= c <= 90 else c])
        ords = [struct.unpack_from("<I", blob, code_off + text_size + 4 * k)[0]
                for k in range(total, total + count)]
        assert all(0 < o <= 65535 for o in ords), "bad ordinal"
        out.append((key.decode(), ords))
        total += count
    assert text_size + 4 * total <= struct.unpack_from("<i", blob, 48)[0]
    return out


def fix_crc(blob):
    blob = bytearray(blob)
    header_size = struct.unpack_from("<I", blob, 100)[0]
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:header_size])))
    return bytes(blob)


def main():
    tmp = tempfile.mkdtemp(prefix="r1_multiimport_")
    try:
        asm, obj, elf = (os.path.join(tmp, x) for x in ("t.s", "t.o", "t.elf"))
        open(asm, "w").write(ASM)
        r = run(["as", "--32", "-o", obj, asm])
        if r.returncode:
            print("FAIL: as:", r.stderr.strip()[:200]); return 1
        r = run(["ld", "-m", "elf_i386", "--emit-relocs", "-e", "_start",
                 "-Ttext", hex(BASE), "-Tdata", hex(BASE + 0x100000),
                 "--defsym", "euser_fn_a=" + hex(BASE + IAT),
                 "--defsym", "euser_fn_b=" + hex(BASE + IAT + 4),
                 "--defsym", "gdi_fn=" + hex(BASE + IAT + 8),
                 "-o", elf, obj])
        if r.returncode:
            print("FAIL: ld:", r.stderr.strip()[:200]); return 1
        # Newer binutils emits an allocated .note.gnu.property section that the
        # port's elf2e32.py (correctly) does not understand; the genuine build
        # pipeline uses pre-property toolchains, so strip it for this synthetic ELF.
        r = run(["objcopy", "--remove-section", ".note.gnu.property", elf])
        if r.returncode and b".note.gnu.property" not in r.stderr.encode():
            print("FAIL: objcopy:", r.stderr.strip()[:200]); return 1

        a, b = (os.path.join(tmp, x) for x in ("packer_a.E32", "packer_b.E32"))
        r = run([sys.executable, ELF2E32, elf, a, "--imports", IMPORTS,
                 "--iat-off", hex(IAT)])
        if r.returncode:
            print("FAIL: elf2e32:", r.stderr.strip()[:200]); return 1
        r = run([sys.executable, PACK_MULTI, elf, b, "--imports", IMPORTS,
                 "--iat-start", str(IAT)])
        if r.returncode:
            print("FAIL: pack_multi:", r.stderr.strip()[:200]); return 1
        # The packers stamp different default UID2/UID3; compare the import
        # section and IAT, which are the multi-provider contract.
        ia, ib = open(a, "rb").read(), open(b, "rb").read()
        off = struct.unpack_from("<3I", ia, 100)[2]
        size = 4 + struct.unpack_from("<I", ia, off)[0]
        code_off, _, _ = struct.unpack_from("<3I", ia, 100)
        text = struct.unpack_from("<i", ia, 96)[0]
        slots = slice(code_off + text, code_off + text + 12)
        if ia[off:off + size] != ib[off:off + size] or ia[slots] != ib[slots]:
            print("FAIL: packers disagree on multi-provider import section"); return 1
        blocks = read_blocks(a)
        if blocks != [("euser", [915, 1547]), ("gdi", [12])]:
            print("FAIL: import blocks:", blocks); return 1
        r = run([sys.executable, E32READ, a])
        if r.returncode:
            print("FAIL: e32read:", (r.stdout + r.stderr).strip()[:200]); return 1
        print("OK  two packers emit identical 2-provider import sections; "
              "keys/ordinals verified:", blocks)

        # Legacy single-provider form stays byte-identical within the tree.
        shell = PORT + "/build/user/guishell.elf"
        grouped = None
        if os.path.exists(shell):
            import pack_multi
            image = open(shell, "rb").read()
            ords = [211, 1547, 120, 915, 1548]
            legacy = pack_multi.pack(image, ords, IAT, uid3=0x100000bf)
            grouped = pack_multi.pack(image, [("euser", ords)], IAT,
                                      uid3=0x100000bf)
            if legacy != grouped:
                print("FAIL: grouped single-provider form differs from legacy")
                return 1
            print("OK  pack_multi legacy ordinal list and single-provider "
                  "grouped form are byte-identical")

        # Negative controls: malformed import blocks must be rejected.
        base = open(a, "rb").read()
        (code_off, _d, imp_off) = struct.unpack_from("<3I", base, 100)
        block1 = imp_off + 4 + 8
        name1 = imp_off + struct.unpack_from("<I", base, block1)[0]
        cases = [
            ("dllrefs5", lambda x: struct.pack_into("<i", x, 84, 5), True),
            ("count0", lambda x: struct.pack_into("<i", x, block1 + 4, 0), False),
            ("count513", lambda x: struct.pack_into("<i", x, block1 + 4, 513), False),
            ("nameoob", lambda x: struct.pack_into("<I", x, block1, 0x1000), False),
            ("ordzero", lambda x: struct.pack_into("<I", x, code_off + IAT, 0), False),
            ("notdll", lambda x: x.__setitem__(slice(name1 + 4, name1 + 7), b"dxx"), False),
        ]
        bad = 0
        for name, mutate, recrc in cases:
            blob = bytearray(base)
            mutate(blob)
            if recrc:
                blob = fix_crc(blob)
            path = os.path.join(tmp, "neg_" + name + ".E32")
            open(path, "wb").write(blob)
            r = run([sys.executable, E32READ, path])
            if r.returncode == 0:
                print("FAIL negative accepted:", name); bad += 1
        if bad:
            return 1
        print("OK  all", len(cases), "malformed import sections rejected")
        print("RESULT: PASS (multi-import E32 pack/read validation)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
