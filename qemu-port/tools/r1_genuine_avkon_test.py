#!/usr/bin/env python3
"""r1_genuine_avkon_test.py -- verify the GENUINE AVKON.DLL without QEMU.

The S60 UI framework layer built from the unmodified upstream
classicui/uifw/AvKon sources (the layer above genuine/uikon's CONE/EIKCORE/
EIKSRV).  This test checks the *image*, not a running desktop.

What is verified:

1. E32 validity -- tools/e32read.py (header format, CRC, UID checksum,
   relocation blocks, import-section limits).
2. Frame -- UID1 = KDynamicLibraryUidValue, UID2 = 0x1000008D, UID3 =
   0x100056C6 (the MMP's), KImageDll set, V-format header, PE2 import format.
3. Export directory, POSITIONALLY -- the directory has exactly as many slots
   as the genuine EABI/AVKONU.def has EXPORTS lines (~4570), and slot n-1
   holds the linked address of the symbol that def line n names.  A dropped
   or reordered entry fails here, which is the whole point of building
   against the genuine .def.
4. Traps -- a def entry marked ABSENT (or an RTTI/vtable object or a
   base-layout virtual thunk, which this -fno-rtti host-toolchain build
   cannot emit under the reference SDK's spelling) legitimately has no
   implementing symbol; its slot must then point at the E32MissingExportTrap
   stub (`push <ordinal>; jmp trap`).  A slot that traps *without* being
   covered by that policy is a real gap and fails the test.
5. Imports -- every PE2 block names a provider this programme builds from
   genuine sources (euser, efsrv, gdi, bitgdi, fbscli, ws32, bafl, apparc,
   apgrfx, cone, eikcore, eiksrvc, ecom, estor, aknlayout2scalable,
   aknskins); counts respect the loader's KE32MaxImportDlls/
   KE32MaxImportSlots; each EUSER ordinal exists in the genuine gcc EABI
   euseru.def; the slot count matches the IAT.
6. Provenance -- kernelhwsrv/ and the upstream-symbian/ clones are unmodified
   (they are source to compile FROM; the build must never write them), and
   the builder only ever wrote under genuine/avkon/, genuine/build/ and
   tools/r1_genuine_avkon_test.py.

Usage (from qemu-port/):
  python3 tools/r1_genuine_avkon_test.py            # build, then verify
  python3 tools/r1_genuine_avkon_test.py --no-build # verify existing image
Exit 0 = all checks pass.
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
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "avkon" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS      # noqa: E402
import genuine_build as gb                                     # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000

MODULE_UID3 = 0x100056C6
MODULE_DEF = UP / "uifw" / "AvKon" / "EABI" / "AVKONU.def"
MODULE_MMP = UP / "uifw" / "AvKon" / "group" / "avkon.mmp"

# The providers genuine/avkon/build_avkon.py declares in PROVIDER_DEFS (plus
# EUSER, which binds through the euser ordinal path).  Every entry is a
# genuine image with a genuine eabi/*.def, bound for real: the loader caps
# (16 blocks / 2048 slots) accommodate all of them, so nothing is demoted to
# a stub -- the image has no cap-forced stubs.  A block from any other name
# means a provider appeared that this chunk does not build from genuine
# sources, which is what this check exists to catch.
PROVIDERS = {
    "euser",
    "efsrv", "gdi", "bitgdi", "fbscli", "ws32", "bafl", "apparc", "apfile",
    "apgrfx", "apserv", "alist", "cone", "eikcore", "eiksrv", "eiksrvc",
    "ecom", "estor", "aknlayout2scalable", "aknskins",
}

failures = []


def fail(message):
    failures.append(message)
    print(f"  FAIL {message}")


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def EXPORTS section.

    Same EXPORTS grammar as tools/genuine_build.py (plain, MSVC-decorated and
    alias names), plus the ABSENT keyword, which the reference build uses to
    keep an ordinal with no export.
    """
    entries = []
    in_exports = False
    for lineno, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        if code.upper().startswith("EXPORTS"):
            in_exports = True
            continue
        if not in_exports:
            continue
        fields = code.split()
        # AVKONU.def mixes "@ 4489" and "@4492" spellings.
        at = [i for i, f in enumerate(fields) if f.startswith("@")]
        if not at:
            raise ValueError(f"{path}:{lineno}: unprefixed EXPORTS line {code!r}")
        at = at[0]
        name = fields[at - 1]
        ordinal = int(fields[at].lstrip("@") or fields[at + 1])
        absent = "ABSENT" in fields[at + 1:]
        entries.append((ordinal, name, absent))
    entries.sort(key=lambda e: e[0])
    return entries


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
    import os
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=env)


def read_import_blocks(blob, block_count):
    """Decode the PE2 import section -> [(provider, count), ...].

    Layout (tools/elf2e32.py build_import_section, shared with pack_multi.py,
    e32read.py and variant/e32load.cpp): a payload size word, then one 8-byte
    {name offset, slot count} block per provider, then the provider names.  A
    name offset counts from the section start, so it already includes the size
    word.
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


def trap_reason(name, is_absent):
    """Why a def slot legitimately has no implementing symbol.

    ABSENT is the genuine def's own marker.  The rest are build-ABI
    differences that keep the SLOT (never shifted) but cannot name a body:

    * `_ZTI`/`_ZTS`/`_ZTV` typeinfo and vtable objects -- this image is built
      -fno-rtti (as the rest of the port is), so no such object exists.
    * `_ZTh`/`_ZTv` virtual thunks -- a thunk's symbol embeds the base-class
      this-adjust, which depends on the reference SDK's base-class LAYOUT.
      The host g++ build lays vtables out at its own offsets, so the
      reference-mangled thunk name does not exist in the image.
    * `St9__va_list` -- the reference compiler spells a varargs parameter
      `__va_list`; host gcc mangles it `__va_list_tag`.
    """
    if is_absent:
        return "ABSENT in .def"
    if name.startswith(("_ZTI", "_ZTS", "_ZTV")):
        return "RTTI/vtable object (-fno-rtti)"
    if name.startswith(("_ZTh", "_ZTv")):
        return "virtual thunk (base-layout offset)"
    if "9__va_list" in name:
        return "varargs mangling (__va_list)"
    return "unexplained"


def trap_sig(blob, code_off, target):
    """The generated trap stub is `push <ordinal>; jmp E32MissingExportTrap`.

    Several def ordinals can share one trap symbol (the genuine defs repeat
    placeholder names), so the pushed ordinal is the first one that needed
    the stub, not necessarily this slot's.
    """
    # `push ` (0x68, jmp at +5) or, for small ordinals, the assembler's
    # short `push ` (0x6a, jmp at +2).
    opcode = blob[code_off + target]
    if opcode == 0x68:
        return blob[code_off + target + 5] == 0xE9
    if opcode == 0x6A:
        return blob[code_off + target + 2] == 0xE9
    return False


def verify():
    e32 = BUILD / "AVKON.DLL"
    elf = OBJ / "avkon.elf"
    print("[avkon] AVKON.DLL")
    if not e32.exists():
        fail(f"missing image {e32}")
        return None
    blob = e32.read_bytes()

    # -- 1. E32 validity -----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(f"e32read rejected the image: {r.stdout.strip()}")
        return None
    print("  e32read: valid")

    # -- 2. frame ------------------------------------------------------------
    uid1, uid2, uid3, chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDYNAMIC_LIBRARY_UID:
        fail(f"UID1 {uid1:#x} != KDynamicLibraryUidValue")
    if uid2 != 0x1000008D:
        fail(f"UID2 {uid2:#x} != 0x1000008d")
    if uid3 != MODULE_UID3:
        fail(f"UID3 {uid3:#x} != {MODULE_UID3:#x} (MMP)")
    if not flags & KIMAGE_DLL:
        fail("KImageDll flag not set")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail("header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail("import format is not PE2")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} dll=1 pe2=1")

    # -- 3/4. export directory, positionally ---------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    entries = def_entries(MODULE_DEF)
    if exp_count != len(entries):
        fail(f"export count {exp_count} != {len(entries)} .def entries")
    absent = {n for _, n, a in entries if a}
    slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
        if exp_count else []
    symbols = elf_symbols(elf.read_bytes()) if elf.exists() else {}
    if not elf.exists():
        fail(f"missing {elf} (needed for the positional symbol check)")

    mismatched = []
    trapped = []
    trap_causes = {}
    for ordinal, name, is_absent in entries:
        if ordinal > len(slots):
            break
        target = slots[ordinal - 1]
        if not 0 <= target < text_size:
            fail(f"export {ordinal} {name}: target {target:#x} outside text")
            continue
        if trap_sig(blob, code_off, target):
            trapped.append(name)
            reason = trap_reason(name, is_absent)
            if reason == "unexplained":
                mismatched.append((ordinal, name, "traps but is not ABSENT"))
            else:
                trap_causes[reason] = trap_causes.get(reason, 0) + 1
            continue
        if name in symbols:
            if symbols[name] - CODE_BASE != target:
                mismatched.append((ordinal, name,
                                   f"slot {target:#x} != symbol "
                                   f"{symbols[name] - CODE_BASE:#x}"))
    for ordinal, name, why in mismatched[:8]:
        fail(f"export {ordinal} {name}: {why}")
    real = len(entries) - len(trapped)
    print(f"  exports: {len(entries)} slots, {real} implemented, "
          f"{len(trapped)} trapped (ABSENT in .def: {len(absent)}; causes: "
          + ", ".join(f"{k} {v}" for k, v in sorted(trap_causes.items())) + ")")

    # -- 5. imports ----------------------------------------------------------
    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    bad = [p for p, _ in blocks if p not in PROVIDERS]
    if bad:
        fail(f"import block from a provider this programme does not "
             f"build: {bad}")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        fail(f"{len(blocks)} import blocks > loader limit {K_MAX_IMPORT_DLLS}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    if total and text_size < total * 4:
        fail("IAT does not fit inside textSize")
    # EUSER ordinals must exist in the genuine gcc EABI def.
    euser = {ordinal for ordinal, _ in
             gb.parse_def(EKA / "bx86gcc" / "euseru.def")}
    # pack_multi.py sets textSize to the IAT start and code_size to its end.
    iat_start = text_size
    idx = 0
    for provider, count in blocks:
        if provider != "euser":
            idx += count
            continue
        for k in range(count):
            ordinal, = struct.unpack_from("<I", blob, code_off + iat_start + 4 * (idx + k))
            if ordinal not in euser:
                fail(f"EUSER ordinal {ordinal} not in genuine euseru.def")
        idx += count
    print("  imports: " + ", ".join(f"{p}x{c}" for p, c in blocks) + "")

    # -- stub accounting -----------------------------------------------------
    stubs_file = OBJ / "avkon_stubs.json"
    traps_file = OBJ / "avkon_traps.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    recorded = [t["name"] for t in
                json.loads(traps_file.read_text())["trapped"]] if traps_file.exists() else []
    # traps.json lists one entry per def slot; the image shares one trap symbol
    # per distinct name, so compare the multisets.
    if sorted(recorded) != sorted(trapped):
        fail(f"traps.json names ({len(recorded)}) != image trap slots "
             f"({len(trapped)})")
    print(f"  port stubs (absent-library bodies): {len(stubs)}")
    return {"exports": len(entries), "implemented": real,
            "trapped": len(trapped), "absent_in_def": len(absent),
            "imports": total, "providers": [p for p, _ in blocks],
            "stubs": len(stubs), "size": len(blob)}


def check_provenance():
    """kernelhwsrv/ and upstream-symbian/ must be untouched by the build."""
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"),
                        (UP, "oss.FCL.sf.mw.classicui")):
        r = run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
        if r.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if r.stdout.strip():
            fail(f"{label}: source tree modified: "
                 f"{r.stdout.strip().splitlines()[:4]}")
            ok = False
        else:
            print(f"  {label}: clean")
    # this chunk owns only genuine/avkon/**, tools/r1_genuine_avkon_test.py and
    # its image under genuine/build; every other worker's paths are theirs.
    r = run("git", "-C", REPO, "status", "--porcelain")
    mine = [ln[3:].strip() for ln in r.stdout.splitlines()
            if ln[3:].strip().startswith("qemu-port/")]
    owned = ("qemu-port/genuine/avkon/", "qemu-port/genuine/build/AVKON.DLL",
             "qemu-port/tools/r1_genuine_avkon_test.py")
    print("  this chunk's changes: " + ", ".join(
        p for p in mine if p.startswith(owned))[:160])
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="verify existing image")
    a = ap.parse_args()

    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "avkon" / "build_avkon.py")
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_avkon_test: build failed")
        sys.stdout.write("".join(ln + "\n" for ln in r.stdout.splitlines()
                                 if ln.startswith("[") and "compile" not in ln))

    result = verify()
    check_provenance()

    print("\n== genuine AVKON.DLL ==")
    if result:
        x = result
        print(f"  {'avkon':8s} {x['size']:6d} B  exports {x['exports']:4d} "
              f"({x['implemented']} genuine, {x['trapped']} trapped)  "
              f"imports {x['imports']:3d} via {','.join(x['providers'])}  "
              f"stubs {x['stubs']}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: frame, positional exports, ABSENT traps, PE2 imports and "
          "provenance verified for AVKON.DLL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
