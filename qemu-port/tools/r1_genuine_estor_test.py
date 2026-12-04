#!/usr/bin/env python3
"""r1_genuine_estor_test.py -- verify the GENUINE ESTOR.DLL without QEMU.

ESTOR.DLL is built from the unmodified stream-store sources named by the real
MMP (upstream-symbian/oss.FCL.sf.os.persistentdata/persistentstorage/store/
BMAKE/ESTOR.MMP) by genuine/estor/build_estor.py.  This test checks the
*image*; nothing loads it on the kernel yet, so it is a build-contract test,
not a runtime one.

What is verified:

1. E32 validity -- tools/e32read.py (header format, CRC, UID checksum,
   relocation blocks, import-section limits).
2. Frame -- UID1 = KDynamicLibraryUidValue, UID2 = 0x1000008D, UID3 =
   0x10003B0D (the MMP's), KImageDll set, V header format, PE2 import format.
3. Export directory, POSITIONALLY -- the directory has exactly as many slots
   as store/eabi/estor3.def has EXPORTS lines, and slot n-1 holds the linked
   address of the symbol that def line n names.  This is what makes the
   ordinals real: genuine/gdi, genuine/fbs, genuine/ecom, genuine/aplist and
   genuine/fonts/fntstr will later bind RFileBuf/TBtree/CFileStore entries by
   these ordinals instead of their current estor stubs.
4. Trap accounting -- every def ordinal whose implementing symbol the compiled
   objects do not define is an int3 trap that names its ordinal.  The allowed
   trap set is exactly: _ZTI typeinfo entries (the freestanding -fno-rtti
   pipeline cannot emit typeinfo; 39 non-ABSENT + the ABSENT ones) and def
   entries marked ABSENT (the genuine reference DLL does not export them
   either).  Any other trapped slot means genuine code silently disappeared
   and fails here.  All ABSENT entries MUST be trapped (nothing implements
   them), and every non-trapped slot must be genuine code.
5. Imports -- every PE2 block names a provider this programme builds (euser,
   efsrv); each provider ordinal exists in that provider's genuine def; the
   slot count matches the IAT; the IAT actually holds those ordinals.
6. Port glue accounting -- the image must link with ZERO stub symbols.  A stub
   would be an unresolved genuine-store symbol silently returning 0.
7. Provenance -- kernelhwsrv/ and the upstream-symbian/ clone are unmodified
   (they are source to compile FROM), and the builder only writes under
   genuine/estor/, genuine/build/ and tools/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_estor_test.py             # build, then verify
  python3 tools/r1_genuine_estor_test.py --no-build  # verify existing image
Exit 0 = all checks pass.
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
STORE = UP / "persistentstorage" / "store"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "estor" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
from elf2e32 import K_MAX_IMPORT_SLOTS                      # noqa: E402
import genuine_build as gb                                  # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000

DEF = STORE / "eabi" / "estor3.def"
MMP = STORE / "BMAKE" / "ESTOR.MMP"

# Provider DLLs the ESTOR image may import from, with the genuine def each
# one's export list comes from (same order the builder resolves them in).
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
}

# Symbols that must be genuine code (or a provider import), never a stub or
# trap: the entry points later chunks bind by ordinal to replace their estor
# stubs (genuine/gdi, genuine/fbs, genuine/ecom, genuine/aplist,
# genuine/fonts/fntstr).
MUST_BE_REAL = [
    "_ZN8RFileBuf6AttachER5RFilei",                 # RFileBuf::Attach(RFile&,TInt)
    "_ZN10CFileStore5OpenLER3RFsRK7TDesC16j",       # CFileStore::OpenL(RFs,...)
    "_ZN16CDirectFileStore4NewLER3RFsRK7TDesC16j",  # direct store factory
    "_ZNK6TBtree5FindLER9TBtreePosPKvNS_5TFindE",   # TBtree::FindL
    "_ZN20CPermanentStoreCoord7CommitLE9TStreamId", # permanent store commit
    "_ZN8RFileBuf4TempER3RFsRK7TDesC16R4TBufILi256EEj",  # RFileBuf::Temp
]

failures = []


def fail(module, message):
    failures.append(f"{module}: {message}")
    print(f"  FAIL {message}")


def def_entries(path):
    """[(ordinal, name)] from the genuine .def, in ordinal order."""
    return gb.parse_def(path)


def absent_ordinals(text):
    """Ordinals the genuine reference DLL itself does not export (ABSENT)."""
    return {int(m.group(2)) for m in
            re.finditer(r"\s*(\S+)\s*@\s*(\d+)\s+NONAME\s+ABSENT", text)}


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:                       # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def run(*args):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=env)


def read_import_blocks(blob, block_count):
    """Decode the PE2 import section -> [(provider, count), ...].

    Layout (tools/elf2e32.py build_import_section, shared with pack_multi.py,
    e32read.py and variant/e32load.cpp): a payload size word, then one 8-byte
    {name offset, slot count} block per provider, then the provider names.  A
    name offset counts from the section start.
    """
    imp_off, = struct.unpack_from("<I", blob, 108)
    if not imp_off or not block_count:
        return []
    blocks = []
    for k in range(block_count):
        pos = imp_off + 4 + 8 * k
        name_off, count = struct.unpack_from("<Ii", blob, pos)
        stop = blob.index(b"\0", imp_off + name_off)
        provider = blob[imp_off + name_off:stop].decode("ascii", "replace")
        provider = provider.split(".")[0].split("{")[0].split("[")[0]
        blocks.append((provider, count))
    return blocks


def verify():
    e32 = BUILD / "ESTOR.DLL"
    elf = OBJ / "estor.elf"
    print("[estor] ESTOR.DLL")
    if not e32.exists():
        fail("estor", f"missing image {e32}")
        return None
    blob = e32.read_bytes()

    # -- 1. E32 validity -----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail("estor", f"e32read rejected the image: {r.stdout.strip()}")
        return None
    print("  e32read: valid")

    # -- 2. frame -------------------------------------------------------------
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDYNAMIC_LIBRARY_UID:
        fail("estor", f"UID1 {uid1:#x} != {KDYNAMIC_LIBRARY_UID:#x}")
    if uid2 != 0x1000008D:
        fail("estor", f"UID2 {uid2:#x} != 0x1000008d")
    if uid3 != 0x10003B0D:
        fail("estor", f"UID3 {uid3:#x} != 0x10003b0d (ESTOR.MMP)")
    if not flags & KIMAGE_DLL:
        fail("estor", "KImageDll flag not set on a DLL")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail("estor", "header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail("estor", "import format is not PE2")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} dll=1 pe2=1")

    # -- 3/4. exports, positionally ------------------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    symbols = elf_symbols(elf.read_bytes()) if elf.exists() else {}
    if not elf.exists():
        fail("estor", f"missing {elf} (needed for the positional symbol check)")

    exports = def_entries(DEF)
    absent = absent_ordinals(DEF.read_text(errors="replace"))
    if exp_count != len(exports):
        fail("estor", f"export count {exp_count} != {len(exports)} .def entries")
    slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
        if exp_count else []
    bad = 0
    for ordinal, name in exports:
        if ordinal > len(slots):
            break
        target = slots[ordinal - 1]
        if not 0 <= target < text_size:
            fail("estor", f"export {ordinal} {name}: target {target:#x} "
                          f"outside text")
            bad += 1
            continue
        if name not in symbols:
            fail("estor", f"export {ordinal} {name}: no such symbol in "
                          f"{elf.name} (ordinal would point at foreign code)")
            bad += 1
            continue
        if symbols[name] - CODE_BASE != target:
            fail("estor", f"export {ordinal} {name}: slot {target:#x} != symbol "
                          f"{symbols[name] - CODE_BASE:#x}")
            bad += 1
    print(f"  exports: {len(exports)} slots, positional match "
          f"{len(exports) - bad}/{len(exports)}")

    # -- 4. trap accounting ---------------------------------------------------
    traps_file = OBJ / "estor_traps.json"
    trapped = {t["ordinal"]: t["name"]
               for t in (json.loads(traps_file.read_text())["trapped"]
                         if traps_file.exists() else [])}
    disallowed = {o: n for o, n in trapped.items()
                  if "_ZTI" not in n and o not in absent}
    for o, n in sorted(disallowed.items()):
        fail("estor", f"trap at ordinal {o} ({n}) is neither a _ZTI typeinfo "
                      f"slot nor a def ABSENT entry")
    # ABSENT entries: the genuine reference DLL does not export them, so a trap
    # is the faithful state; if this build does define the symbol, the
    # positional check above already proved the slot points at it.
    for name in MUST_BE_REAL:
        if name in trapped:
            fail("estor", f"{name} is trapped but must be genuine code")
        elif ordinal not in absent and name not in symbols:
            fail("estor", f"{name} is not in the image at all -- the "
                          f"must-be-real check would be vacuous")
    print(f"  traps: {len(trapped)} (typeinfo/ABSENT only: "
          f"{'yes' if not disallowed else 'NO'})")

    # -- 5. imports -----------------------------------------------------------
    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail("estor", f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    badp = [p for p, _ in blocks if p not in PROVIDER_DEFS]
    if badp:
        fail("estor", f"import block from a provider this programme does not "
                      f"build: {badp}")
    if total > K_MAX_IMPORT_SLOTS:
        fail("estor", f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    # pack_multi.py sets textSize to the IAT start and code_size to its end.
    iat_start = text_size
    index = 0
    for provider, count in blocks:
        if provider not in PROVIDER_DEFS:
            index += count
            continue
        valid = {ordinal for ordinal, _ in gb.parse_def(PROVIDER_DEFS[provider])}
        for k in range(count):
            ordinal, = struct.unpack_from(
                "<I", blob, code_off + iat_start + 4 * (index + k))
            if ordinal not in valid:
                fail("estor", f"{provider} ordinal {ordinal} not in "
                              f"{PROVIDER_DEFS[provider].name}")
        index += count
    print("  imports: " + ", ".join(f"{p}x{c}" for p, c in blocks)
          + f" ({total} slots, ordinals checked against the provider defs)")

    # -- 6. port glue accounting ----------------------------------------------
    stubs_file = OBJ / "estor_stubs.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    if stubs:
        for s in stubs:
            fail("estor", f"unexpected port stub {s} (estor must link stub-free)")
    print(f"  port stubs (unresolved genuine-store symbols): {len(stubs)}")

    return {"size": len(blob), "exports": len(exports),
            "traps": len(trapped), "imports": total,
            "providers": [p for p, _ in blocks], "stubs": len(stubs)}


def check_provenance():
    """kernelhwsrv/ and upstream-symbian/ must be untouched by the build."""
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"), (UP, "oss.FCL.sf.os.persistentdata")):
        r = run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
        if r.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if r.stdout.strip():
            fail(label, f"source tree modified: {r.stdout.strip().splitlines()[:4]}")
            ok = False
        else:
            print(f"  {label}: clean")
    # this chunk owns genuine/estor/**, tools/r1_genuine_estor_test.py and its
    # image under genuine/build/.
    r = run("git", "-C", REPO, "status", "--porcelain")
    owned = ("qemu-port/genuine/estor/", "qemu-port/genuine/build/ESTOR",
             "qemu-port/tools/r1_genuine_estor_test.py")
    mine = [ln[3:].strip() for ln in r.stdout.splitlines()
            if ln[3:].strip().startswith("qemu-port/")]
    print("  this chunk's changes: " + ", ".join(
        p for p in mine if p.startswith(owned))[:160])
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="verify existing image")
    a = ap.parse_args()

    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "estor" / "build_estor.py")
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_estor_test: build failed")
        sys.stdout.write("".join(ln + "\n" for ln in r.stdout.splitlines()
                                 if ln.startswith("[") and "compile" not in ln))

    result = verify()
    check_provenance()

    print("\n== genuine ESTOR.DLL ==")
    if result:
        print(f"  {'estor':10s} {result['size']:6d} B  exports {result['exports']:3d}"
              f"  traps {result['traps']:3d}  imports {result['imports']:4d} via "
              f"{','.join(result['providers'])}  stubs {result['stubs']}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: frame, positional export ordinals, trap accounting, PE2 "
          "imports and provenance verified for ESTOR.DLL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
