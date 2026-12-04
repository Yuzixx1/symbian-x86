#!/usr/bin/env python3
"""r1_genuine_appfw_test.py -- verify the GENUINE APPARC/APFILE/APGRFX images
without QEMU.

Builds and then checks the three images the genuine MMPs describe, from the
unmodified upstream sources in
upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture:

  group/APPARC.MMP  TARGETTYPE dll  UID 0x1000008D 0x10003A3D -> APPARC.DLL
                    (no deffile statement; export order = eabi/APPARCU.DEF)
  group/APFILE.MMP  TARGETTYPE dll  UID 0x1000008D 0x10003A3B -> APFILE.DLL
                    deffile apfile_legacy.def (non-UIF) -> eabi/apfile_legacyu.def
  group/APGRFX.MMP  TARGETTYPE dll  UID 0x1000008D 0x10003A3C -> APGRFX.DLL
                    deffile apgrfx_legacy.def (non-UIF) -> eabi/apgrfx_legacyu.def

What is verified, per image:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Frame             -- UID1 = KDynamicLibraryUidValue, UID2 = 0x1000008D, the
                        MMP's UID3, KImageDll set, V-format header, PE2 imports.
3. Export directory, POSITIONALLY -- the directory has exactly as many slots as
   the module's genuine eabi .def has EXPORTS lines, and slot n-1 holds the
   linked address of the symbol def line n names.  A dropped or reordered
   entry fails here, which is the point of building against the genuine .def.
4. Traps             -- a def entry marked ABSENT (the legacy defs' UIF-only
   slots) or an RTTI/vtable object a -fno-rtti build cannot emit legitimately
   has no body; its slot must then point at the E32MissingExportTrap stub
   (`push <ordinal>; jmp trap`).  A trapping slot that is NOT ABSENT/RTTI is a
   real gap and fails.
5. Imports           -- at most KE32MaxImportDlls provider blocks, each naming
   a provider whose genuine .def is in this tree; slot counts add up to the
   IAT; every EUSER ordinal exists in the genuine gcc EABI euseru.def.
6. Identity          -- each image carries its genuine panic-category literal
   in UTF-16 (APASTD.CPP "APPARC", APFSTD.CPP "APFILE", APGSTD.CPP
   "APGRFX") and implements a characteristic API export at its genuine
   ordinal: CApaProcess::NewL(RFs&) for APPARC, CApaScanningRuleBasedPlugIns::
   NewL for APFILE, RApaLsSession::StartDocument(const TDesC16&,TUid,
   TThreadId,RApaLsSession::TLaunchType) for APGRFX.
7. Provenance        -- kernelhwsrv/ and the upstream-symbian/ clones are
   unmodified (source to compile FROM, never written), and the builder only
   wrote under genuine/appfw/ and genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_appfw_test.py            # build all three, verify
  python3 tools/r1_genuine_appfw_test.py --no-build # verify existing images
Exit 0 = all checks pass.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
UPAPP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
UPUI = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "appfw" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS   # noqa: E402
import genuine_build as gb                                  # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000

AARCH = UPAPP / "appfw" / "apparchitecture"

# Providers an appfw image may import from: the genuine .def of each is the
# ordinal source for that resident DLL.  APMIME is absent on purpose -- it is
# compiled into every image (see genuine/appfw/build_appfw.py), as in the
# aplist chunk.
PROVIDERS = {"euser", "efsrv", "gdi", "bitgdi", "fbscli", "ws32", "bafl",
             "apparc", "apfile", "apgrfx", "apserv", "estor"}

MODULES = {
    "apparc": {
        "out": "APPARC.DLL",
        "uid3": 0x10003A3D,
        "def": AARCH / "eabi" / "APPARCU.DEF",
        "mmp": AARCH / "group" / "APPARC.MMP",
        "srcs": 12,         # MMP SOURCEs
        "extra": 4,         # compiled-in APMIME translation units
        "panic": "APPARC",  # APASTD.CPP KAppArcPanic
        "identity": "_ZN11CApaProcess4NewLERK3RFs",   # CApaProcess::NewL(RFs&)
    },
    "apfile": {
        "out": "APFILE.DLL",
        "uid3": 0x10003A3B,
        "def": AARCH / "eabi" / "apfile_legacyu.def",
        "mmp": AARCH / "group" / "APFILE.MMP",
        "srcs": 6,
        "extra": 4,
        "panic": "APFILE",  # APFSTD.CPP KAppFilePanic
        "identity": "_ZN28CApaScanningRuleBasedPlugIns4NewLEv",
    },
    "apgrfx": {
        "out": "APGRFX.DLL",
        "uid3": 0x10003A3C,
        "def": AARCH / "eabi" / "apgrfx_legacyu.def",
        "mmp": AARCH / "group" / "APGRFX.MMP",
        "srcs": 14,
        "extra": 4,
        "panic": "APGRFX",  # APGSTD.CPP KApGrfxPanic
        "identity": "_ZN13RApaLsSession13StartDocumentERK7TDesC164TUidR9TThreadIdNS_11TLaunchTypeE",
    },
}

failures = []


def fail(module, message):
    failures.append(f"{module}: {message}")
    print(f"  FAIL {message}")


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def EXPORTS section.

    Same EXPORTS grammar as tools/genuine_build.py (plain, MSVC-decorated and
    alias names), plus the ABSENT keyword the reference build uses to keep an
    ordinal with no export behind it.
    """
    entries = []
    in_exports = False
    for lineno, line in enumerate(Path(path).read_text(errors="replace").splitlines(), 1):
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        if code.upper().startswith("EXPORTS"):
            in_exports = True
            continue
        if not in_exports:
            continue
        fields = code.split()
        if "@" not in fields:
            raise ValueError(f"{path}:{lineno}: unprefixed EXPORTS line {code!r}")
        at = fields.index("@")
        entries.append((int(fields[at + 1]), fields[at - 1],
                        "ABSENT" in fields[at + 2:]))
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
        name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * k)
        stop = blob.index(b"\0", imp_off + name_off)
        provider = blob[imp_off + name_off:stop].decode("ascii", "replace")
        provider = provider.split(".")[0].split("{")[0].split("[")[0]
        blocks.append((provider, count))
    return blocks


def trap_reason(name, is_absent):
    """Why a def slot legitimately has no implementing symbol."""
    if is_absent:
        return "ABSENT in .def"
    if name.startswith(("_ZTI", "_ZTS", "_ZTV")):
        return "RTTI/vtable object (-fno-rtti)"
    return "unexplained"


def trap_sig(blob, code_off, target):
    """The generated trap stub is `push <ordinal>; jmp E32MissingExportTrap`."""
    opcode = blob[code_off + target]
    if opcode == 0x68:
        return blob[code_off + target + 5] == 0xE9
    if opcode == 0x6A:
        return blob[code_off + target + 2] == 0xE9
    return False


def verify(module):
    info = MODULES[module]
    e32 = BUILD / info["out"]
    elf = OBJ / f"{module}.elf"
    pr = f"[{module}] {e32.name}"
    print(pr)
    if not e32.exists():
        fail(module, f"missing image {e32}")
        return None
    blob = e32.read_bytes()

    # -- 1. E32 validity -----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(module, f"e32read rejected the image: {r.stdout.strip()}{r.stderr.strip()}")
        return None
    print("  e32read: valid")

    # -- 2. frame -------------------------------------------------------------
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDYNAMIC_LIBRARY_UID:
        fail(module, f"UID1 {uid1:#x} != KDynamicLibraryUidValue")
    if uid2 != 0x1000008D:
        fail(module, f"UID2 {uid2:#x} != 0x1000008d")
    if uid3 != info["uid3"]:
        fail(module, f"UID3 {uid3:#x} != {info['uid3']:#x} (MMP)")
    if not flags & KIMAGE_DLL:
        fail(module, "KImageDll flag not set")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail(module, "header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail(module, "import format is not PE2")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} dll=1 pe2=1")

    # -- 3/4. export directory, positionally ----------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    entries = def_entries(info["def"])
    if exp_count != len(entries):
        fail(module, f"export count {exp_count} != {len(entries)} .def entries")
    slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
        if exp_count else []
    if not elf.exists():
        fail(module, f"missing {elf} (needed for the positional symbol check)")
        return None
    symbols = elf_symbols(elf.read_bytes())

    mismatched, trapped, causes = [], [], {}
    for ordinal, name, absent in entries:
        if ordinal > len(slots):
            break
        target = slots[ordinal - 1]
        if not 0 <= target < text_size:
            fail(module, f"export {ordinal} {name}: target {target:#x} outside text")
            continue
        if trap_sig(blob, code_off, target):
            trapped.append(name)
            reason = trap_reason(name, absent)
            if reason == "unexplained":
                mismatched.append((ordinal, name, "traps but is not ABSENT/RTTI"))
            else:
                causes[reason] = causes.get(reason, 0) + 1
            continue
        if name not in symbols:
            mismatched.append((ordinal, name, "slot does not trap and the symbol "
                                             "is not in the image"))
        elif symbols[name] - CODE_BASE != target:
            mismatched.append((ordinal, name,
                               f"slot {target:#x} != symbol "
                               f"{symbols[name] - CODE_BASE:#x}"))
    for ordinal, name, why in mismatched[:8]:
        fail(module, f"export {ordinal} {name}: {why}")
    real = len(entries) - len(trapped)
    print(f"  exports: {len(entries)} slots, {real} implemented, "
          f"{len(trapped)} trapped (" +
          ", ".join(f"{k} {v}" for k, v in sorted(causes.items())) + ")")

    # -- 5. imports ------------------------------------------------------------
    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(module, f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        fail(module, f"{len(blocks)} import blocks > loader cap {K_MAX_IMPORT_DLLS}")
    bad = [p for p, _ in blocks if p not in PROVIDERS]
    if bad:
        fail(module, f"import block from a provider with no genuine def: {bad}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(module, f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    if total and text_size < total * 4:
        fail(module, "IAT does not fit inside textSize")
    euser = {ordinal for ordinal, _ in
             gb.parse_def(EKA / "bx86gcc" / "euseru.def")}
    idx = 0
    for provider, count in blocks:
        if provider == "euser":
            for k in range(count):
                ordinal, = struct.unpack_from(
                    "<I", blob, code_off + text_size + 4 * (idx + k))
                if ordinal not in euser:
                    fail(module, f"EUSER ordinal {ordinal} not in genuine euseru.def")
        idx += count
    print("  imports: " + ", ".join(f"{p}x{c}" for p, c in blocks) +
          f" ({total} slots, {len(blocks)}/{K_MAX_IMPORT_DLLS} blocks)")

    # -- 6. identity ------------------------------------------------------------
    if info["panic"].encode("utf-16-le") not in blob:
        fail(module, f'panic category "{info["panic"]}" not in the image '
                     f"(the module's _LIT in *STD.CPP)")
    else:
        print(f'  identity: "{info["panic"]}" panic literal present (UTF-16)')
    id_sym = info["identity"]
    if id_sym not in dict((n, True) for _, n, _ in entries):
        fail(module, f"identity export {id_sym} not in the .def")
    elif id_sym in trapped:
        fail(module, f"identity export {id_sym} is trapped, not implemented")
    elif id_sym not in symbols:
        fail(module, f"identity export {id_sym} has no ELF symbol")
    else:
        ordinal = next(o for o, n, _ in entries if n == id_sym)
        if symbols[id_sym] - CODE_BASE != slots[ordinal - 1]:
            fail(module, f"identity export {id_sym}: slot does not point at it")
        else:
            print(f"  identity: {id_sym} implemented at genuine ordinal "
                  f"{ordinal}")

    # -- stub accounting ----------------------------------------------------------
    stubs_file = OBJ / f"{module}_stubs.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    if stubs:
        print(f"  generated link stubs (should be none): {stubs}")
        fail(module, f"{len(stubs)} symbol(s) had no genuine body nor manual "
                     f"stub: {stubs[:4]}")
    hand = sorted(p.name for p in (PORT / "genuine" / "appfw" / "imports").glob("*.cpp"))
    print(f"  hand-written substitution units: {', '.join(hand)}")
    return {"module": module, "exports": len(entries), "implemented": real,
            "trapped": len(trapped), "imports": total,
            "providers": [p for p, _ in blocks], "size": len(blob)}


def check_sources():
    """The images must be built from the whole non-UIF MMP source set."""
    print("[sources] MMP source sets (non-UIF branch)")
    for name, info in MODULES.items():
        mmp = info["mmp"].read_text(errors="replace")
        # Count only the `source` keyword's file arguments: SOURCEPATH and
        # DEFFILE also start with "source"/"def" and must not be mistaken for
        # it.  Sources inside `#ifdef SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK`
        # belong to the UIF branch these images do not build (the build uses
        # the legacy .def and skips apgupdate.cpp); sources inside the #ifndef
        # UIF branch (apfile's apinstallationmonitor.cpp) DO belong here.
        listed = 0
        skip = False
        for line in mmp.splitlines():
            code = line.split("//")[0].strip()
            if code.startswith("#ifdef SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK"):
                skip = True
                continue
            if code.startswith("#ifndef SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK"):
                skip = False
                continue
            if code.startswith("#endif"):
                skip = False
                continue
            if skip:
                continue
            fields = code.split()
            if fields and fields[0].lower() == "source":
                listed += sum(1 for f in fields[1:] if f.lower().endswith(".cpp"))
        expect = info["srcs"]
        if listed != expect:
            fail(name, f"{info['mmp'].name} lists {listed} source(s), the build "
                       f"module describes {expect} -- update MODULES")
        else:
            print(f"  {info['mmp'].name}: {listed} SOURCEs + {info['extra']} "
                  f"compiled-in APMIME units")


def check_provenance():
    """kernelhwsrv/ and upstream-symbian/ must be untouched by the build."""
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"),
                        (UPAPP, "oss.FCL.sf.mw.appsupport"),
                        (UPOS, "oss.FCL.sf.os.ossrv"),
                        (GRAPH, "oss.FCL.sf.os.graphics"),
                        (UPUI, "oss.FCL.sf.mw.classicui")):
        r = run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
        if r.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if r.stdout.strip():
            fail(label, f"source tree modified: {r.stdout.strip().splitlines()[:4]}")
            ok = False
        else:
            print(f"  {label}: clean")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="verify existing images")
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="only this image (repeatable)")
    a = ap.parse_args()

    modules = a.module or ["apparc", "apfile", "apgrfx"]
    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "appfw" / "build_appfw.py",
                *[f"--module={m}" for m in modules])
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_appfw_test: build failed")
        sys.stdout.write("".join(ln + "\n" for ln in r.stdout.splitlines()
                                 if ln.startswith("[") and "compile" not in ln))

    check_sources()
    results = [x for x in (verify(m) for m in modules) if x]
    check_provenance()

    print("\n== genuine APPARC/APFILE/APGRFX images ==")
    for x in results:
        print(f"  {x['module']:7s} {x['size']:6d} B  exports {x['exports']:3d} "
              f"({x['implemented']} genuine, {x['trapped']} trapped)  "
              f"imports {x['imports']:3d} via {','.join(x['providers'])}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: frame, positional exports, ABSENT/RTTI traps, PE2 import "
          "blocks and provenance verified for all three images")
    return 0


if __name__ == "__main__":
    sys.exit(main())
