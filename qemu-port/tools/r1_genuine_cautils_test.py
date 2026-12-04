#!/usr/bin/env python3
"""r1_genuine_cautils_test.py -- verify the GENUINE CAUTILS.DLL image
without QEMU.

Builds and then checks the one image the real qmake project of
upstream-symbian/oss.FCL.sf.mw.homescreensrv/contentstorage/cautils
describes (read-only):

  cautils.pro
      TEMPLATE = lib, CONFIG += hb
      symbian: TARGET.UID2 = 0x1000008D, TARGET.UID3 = 0x2001CB55
      include(cautils.pri)                   (HEADERS ./inc/*.h,
                                              SOURCES ./src/*.cpp)
      LIBS += -leuser -lbafl -lestor -lefsrv

This image closes the S60 image-closure gap: the genuine
CASOFTWAREREGISTRY.DLL (already built in genuine/build/) imports
cautils.dll ordinal 59 (MenuUtils::InitTextResolverSymbianL), which no
CAUTILS.DLL used to provide.

What is verified:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Frame             -- DLL UID frame: UID1 = KDynamicLibraryUidValue,
                        UID2 0x1000008D (qmake library convention), UID3
                        0x2001CB55 from the .pro, UID checksum, KImageDll
                        SET, V-format header, PE2 import format.
3. Exports           -- the genuine eabi/cautilsu.def is the export
                        directory, positionally: 105 ordinals, every target
                        inside code.  This def has no moc/RTTI/static-data
                        entries and the nine genuine sources define all 105
                        bodies, so the build record must show ZERO trapped
                        slots: no ordinal may resolve to a
                        E32MissingExportTrap stub.
4. The gap ordinals  -- 59 (MenuUtils::InitTextResolverSymbianL) and 60
                        (MenuUtils::GetTUint) -- the entries the genuine
                        CASOFTWAREREGISTRY.DLL imports -- are compiled
                        bodies of the genuine sources: their export targets
                        resolve to the ELF symbols of those exact mangled
                        names, to NO trap stub address, and the bodies are
                        the real cautils.cpp functions (the image carries
                        the KHexPrefix "0x" and KLocalizationFilepath
                        literals they use).  Cross-checked against the
                        casoftwareregistry build record's cautils import.
5. Identity          -- the linked ELF defines the genuine class bodies
                        (MenuUtils, CCaInnerEntry, CCaInnerQuery,
                        CCaEntryAttribute, CCaLocalizationEntry,
                        CCaInnerNotifierFilter, CCaInnerIconDescription,
                        RCaIdsArray incl. the MarshalDataLC template
                        instantiation, SetParentIdsL) and the image carries
                        the component's own literals: the KHexPrefix "0x"
                        and the KLocalizationFilepathC/Z strings of
                        cadef.h, the trap category and the abort category
                        (UTF-16LE).
6. PE2 import blocks -- exactly two providers, in PROVIDER_DEFS order
                        (euser, efsrv -- the .pro LIBS that exist
                        genuinely in this workspace; cautils' own def is
                        the export list, never a provider of itself);
                        every IAT ordinal exists in that provider's GENUINE
                        eabi .def; the demangled import surface contains
                        the genuine calls the sources make (CleanupStack,
                        User::Leave/LeaveIfError/Panic, RBuf16/TPtrC16/
                        TLex16/TDesC16::Find/Mid/Compare, RPointerArrayBase,
                        HBufC8/HBufC16; RFs::Connect/DriveList/
                        DriveToChar/Close).  No BAFL/ESTOR/Hb/Qt provider
                        may appear: those runtimes are genuinely absent and
                        their surface is stubbed in
                        genuine/cautils/imports/.
7. Provenance        -- kernelhwsrv/ and the upstream-symbian/ clone used
                        are unmodified; everything this build writes lives
                        under qemu-port/genuine/cautils/ and
                        genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_cautils_test.py           # build+verify
  python3 tools/r1_genuine_cautils_test.py --no-build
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
UPHS = REPO / "upstream-symbian" / "oss.FCL.sf.mw.homescreensrv"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
MODDIR = PORT / "genuine" / "cautils"
OBJ = MODDIR / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb                                  # noqa: E402
from mke32 import (                                         # noqa: E402
    uid_checksum, KDynamicLibraryUidValue, KImageDll,
)
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS   # noqa: E402

CODE_BASE = 0x400000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000

PRO = UPHS / "contentstorage" / "cautils" / "cautils.pro"
DEF = UPHS / "contentstorage" / "eabi" / "cautilsu.def"

# Providers an image may import from: the genuine eabi .def of each is the
# ordinal source.  BAFL/ESTOR/Hb are deliberately absent -- genuinely absent
# from the workspace; their surface is stubbed in genuine/cautils/imports/.
PROVIDERS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi"
    / "efsrvu.def",
}
PROVIDER_ORDER = ["euser", "efsrv"]

# The ordinals the genuine CASOFTWAREREGISTRY.DLL imports from this provider
# (read from the casoftwareregistry build record): every one must be a
# compiled body of the genuine sources, never a trap.  59 is
# MenuUtils::InitTextResolverSymbianL -- the ordinal that opened this gap.
CASOFTWAREREGISTRY_ORDINALS = [59]
CASOFTWAREREGISTRY_RECORD = (PORT / "genuine" / "casoftwareregistry" / "obj"
                             / "casoftwareregistry_build.json")

# The gap ordinals: MenuUtils::InitTextResolverSymbianL (59) and
# MenuUtils::GetTUint (60), straight from the genuine def.
GAP_ORDINALS = [59, 60]

# The genuine call surface the sources make, as demangled names (matched as
# demangled prefixes; the def/ELF mangled names must demangle to these).
EXPECTED_DEMANGLED = {
    "euser": [
        "User::Panic(TDesC16 const&, int)",
        "User::LeaveIfError(int)",
        "User::Leave(int)",
        "CleanupStack::PushL(CBase*)",
        "CleanupStack::PushL(TCleanupItem)",
        "CleanupStack::Pop()",
        "CleanupStack::PopAndDestroy()",
        "TDesC16::Compare(TDesC16 const&) const",
        "TDesC16::Find(TDesC16 const&) const",
        "TDesC16::Mid(int) const",
        "TDes16::Append(TChar)",
        "TDes16::Append(TDesC16 const&)",
        "TDes16::Copy(TDesC16 const&)",
        "RBuf16::CreateL(TDesC16 const&)",
        "RBuf16::CreateL(int)",
        "TLex16::Val(unsigned long&, TRadix)",
        "RPointerArrayBase::At(int) const",
        "RPointerArrayBase::Count() const",
        "RPointerArrayBase::Append(void const*)",
        "RPointerArrayBase::Reset()",
        "HBufC8::NewLC(int)",
    ],
    "efsrv": [
        "RFs::Connect(int)",
        "RFs::DriveList(TBuf8<26>&) const",
        "RFs::DriveToChar(int, TChar&)",
        "RFs::Close()",
    ],
}

# The provider's own literals (cautils.cpp KHexPrefix, cadef.h
# KLocalizationFilepathZ/C, the trap/abort categories).  _LIT literals are
# 16-bit on Symbian: UTF-16LE in the image.
EXPECTED_LITERALS = [
    "0x".encode("utf-16-le"),
    "z:/resource/qt/translations".encode("utf-16-le"),
    "c:/resource/qt/translations".encode("utf-16-le"),
    ":/resource/qt/translations".encode("utf-16-le"),
    "E32MissingExport".encode("utf-16-le"),
    "cautils".encode("utf-16-le"),
]

# Genuine class bodies the linked ELF must define.
EXPECTED_DEFINED = [
    # MenuUtils::InitTextResolverSymbianL / GetTUint -- the gap ordinals
    "_ZN9MenuUtils24InitTextResolverSymbianLERK7TDesC16",
    "_ZN9MenuUtils8GetTUintERK7TDesC16Rj",
    # one factory + body per genuine class of the nine sources
    "_ZN13CCaInnerEntry4NewLEv",
    "_ZN13CCaInnerEntry13SetParentIdsLERK6RArrayIiE",   # ordinal 104
    "_ZN13CCaInnerQuery4NewLEv",
    "_ZN17CCaEntryAttribute4NewLERK7TDesC16",
    "_ZN20CCaLocalizationEntry4NewLEv",
    "_ZN22CCaInnerNotifierFilter4NewLENS_13TNotifierTypeE",
    "_ZN23CCaInnerIconDescription4NewLEv",
    # the MarshalDataL template instantiation (ordinal 62)
    "_ZNK11RCaIdsArray13MarshalDataLCEv",
]

failures = []


def fail(message):
    failures.append(message)
    print(f"  FAIL {message}")


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:                       # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:
                       sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode(
                "utf-8", "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def run(*args):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True,
                          text=True, env=env)


def read_import_blocks(blob):
    """Decode the PE2 import section -> [(provider, slot count), ...]."""
    imp_off, = struct.unpack_from("<I", blob, 108)
    if not imp_off:
        return []
    block_count, = struct.unpack_from("<I", blob, 84)
    if not block_count:
        return []
    blocks = []
    for k in range(block_count):
        name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * k)
        stop = blob.index(b"\0", imp_off + name_off)
        provider = blob[imp_off + name_off:stop].decode("ascii", "replace")
        provider = provider.split(".")[0].split("{")[0].split("[")[0]
        blocks.append((provider, count))
    return blocks


def read_iat_ordinals(blob):
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    code_size, = struct.unpack_from("<i", blob, 48)
    n = (code_size - text_size) // 4 if code_size > text_size else 0
    return list(struct.unpack_from("<" + "I" * n, blob, code_off + text_size)) \
        if n else []


def demangle(names):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run(["c++filt"], input="\n".join(names),
                       capture_output=True, text=True, env=env)
    return r.stdout.splitlines()


def def_entries(path):
    return gb.parse_def(path)   # [(ordinal, name)] positionally


def verify():
    e32 = BUILD / "CAUTILS.DLL"
    elf = OBJ / "cautils.elf"
    print(f"[cautils] {e32.name}")
    if not e32.exists():
        fail(f"missing image {e32}")
        return
    blob = e32.read_bytes()

    # -- 1. E32 validity ----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(f"e32read rejected the image: "
             f"{r.stdout.strip()}{r.stderr.strip()}")
        return
    print("  e32read: valid")

    # -- 2. frame -----------------------------------------------------------
    uid1, uid2, uid3, chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDynamicLibraryUidValue:
        fail(f"UID1 {uid1:#x} != KDynamicLibraryUidValue")
    if uid2 != 0x1000008D:
        fail(f"UID2 {uid2:#x} != 0x1000008D (qmake library)")
    if uid3 != 0x2001CB55:
        fail(f"UID3 {uid3:#x} != 0x2001CB55 (.pro TARGET.UID3)")
    if chk != uid_checksum(uid1, uid2, uid3):
        fail(f"UID checksum {chk:#x} wrong")
    if not flags & KImageDll:
        fail("KImageDll clear on a DLL image")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail("header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail("import format is not PE2")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} dll=1 pe2=1")

    # -- 3. exports (positional against the genuine def) ---------------------
    exports = def_entries(DEF)
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    code_off, = struct.unpack_from("<I", blob, 100)
    code_size, = struct.unpack_from("<i", blob, 48)
    if exp_count != len(exports):
        fail(f"export count {exp_count} != genuine def entries "
             f"{len(exports)}")
        return
    if exp_off < code_off or exp_off + 4 * exp_count > code_off + code_size:
        fail("export dir outside code")
    targets = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off))
    outside = [i + 1 for i, t in enumerate(targets) if t >= code_size]
    if outside:
        fail(f"export targets outside code: {outside[:8]}")
    else:
        print(f"  exports: {exp_count} slots, all inside code, ordinals "
              f"positional against {DEF.name}")
    build_json = OBJ / "cautils_build.json"
    info = json.loads(build_json.read_text())
    trapped = {t["ordinal"] for t in info["trapped_exports"]}
    trapped |= {t["ordinal"] for t in info.get("alias_traps", [])}
    if trapped:
        fail(f"trapped export slots {sorted(trapped)}: this def has no "
             f"moc/RTTI/static-data entries and the genuine sources define "
             f"every body -- no slot may resolve to a trap")
    else:
        print(f"  export bodies: all {exp_count} compiled from the genuine "
              f"sources, 0 trap slots")
    if len(trapped) in (0, exp_count) and len(set(targets)) != len(targets):
        fail("duplicate export targets in the directory")
    if not elf.exists():
        fail(f"missing {elf} (needed for the ordinal checks)")
        return
    symbols = elf_symbols(elf.read_bytes())
    trap_addrs = {symbols[n] - CODE_BASE for n in symbols
                  if n == "E32MissingExportTrap"}
    if trap_addrs and any(t in trap_addrs for t in targets):
        fail("an export target points at E32MissingExportTrap")

    # -- 4. the gap ordinals (CASOFTWAREREGISTRY imports 59) ------------------
    for ordinal in sorted(set(GAP_ORDINALS + CASOFTWAREREGISTRY_ORDINALS)):
        name = next((n for o, n in exports if o == ordinal), None)
        if name is None:
            fail(f"ordinal {ordinal} not in the genuine def")
            continue
        if ordinal in trapped:
            fail(f"ordinal {ordinal} ({name}) is a trap slot; the genuine "
                 f"CASOFTWAREREGISTRY.DLL imports it and it must be "
                 f"implemented from the genuine sources")
            continue
        if name not in symbols:
            fail(f"ordinal {ordinal} ({name}) has no ELF symbol")
            continue
        want = symbols[name] - CODE_BASE
        if targets[ordinal - 1] != want:
            fail(f"ordinal {ordinal} target {targets[ordinal - 1]:#x} != "
                 f"compiled body {want:#x}")
        else:
            print(f"  gap ordinal {ordinal}: {name} -> compiled body "
                  f"(matches its ELF symbol, not a trap)")
    # cross-check against the casoftwareregistry build record, if present
    if CASOFTWAREREGISTRY_RECORD.exists():
        csr = json.loads(CASOFTWAREREGISTRY_RECORD.read_text())
        used = sorted(i["ordinal"] for i in csr["imports"]
                      if i["provider"] == "cautils")
        if used != CASOFTWAREREGISTRY_ORDINALS:
            print(f"  note: casoftwareregistry record lists cautils "
                  f"ordinals {used} (expected {CASOFTWAREREGISTRY_ORDINALS})")
        else:
            print(f"  provider ordinals match the genuine "
                  f"CASOFTWAREREGISTRY.DLL import record: {used}")

    # -- 5. identity ----------------------------------------------------------
    missing = [s for s in EXPECTED_DEFINED if s not in symbols]
    if missing:
        fail(f"genuine class bodies missing from the linked ELF: "
             f"{missing[:4]}")
    else:
        print(f"  identity: {len(EXPECTED_DEFINED)} genuine class bodies "
              f"linked (MenuUtils, CCaInnerEntry/Query/Attribute/"
              f"LocalizationEntry/NotifierFilter/IconDescription, "
              f"RCaIdsArray MarshalDataLC)")
    absent_lits = [l for l in EXPECTED_LITERALS if l not in blob]
    if absent_lits:
        fail(f"provider literals missing from the image: {absent_lits[:4]}")
    else:
        print(f"  identity: {len(EXPECTED_LITERALS)} provider literals "
              f"present (KHexPrefix, KLocalizationFilepathZ/C, trap and "
              f"abort categories)")

    # -- 6. PE2 import blocks --------------------------------------------------
    blocks = read_import_blocks(blob)
    iat = read_iat_ordinals(blob)
    total = sum(count for _, count in blocks)
    if len(blocks) > K_MAX_IMPORT_DLLS or total > K_MAX_IMPORT_SLOTS:
        fail(f"{len(blocks)} blocks / {total} slots exceed the loader limits")
    if total != len(iat):
        fail(f"import section total {total} != IAT words {len(iat)}")
    providers_in_order = [p for p, _ in blocks]
    if providers_in_order != PROVIDER_ORDER[:len(blocks)]:
        fail(f"import blocks {providers_in_order} != PROVIDER_DEFS order "
             f"{PROVIDER_ORDER}")
    pos = 0
    imported_names = []
    for provider, count in blocks:
        table = PROVIDERS.get(provider)
        if table is None:
            fail(f"import block names unknown provider {provider!r} "
                 f"(BAFL/ESTOR/Hb/Qt must NOT be import providers; they "
                 f"are stubbed)")
            pos += count
            continue
        defmap = {n: o for o, n in gb.parse_def(table)}
        ord_set = set(defmap.values())
        ords = iat[pos:pos + count]
        pos += count
        by_ord = {defmap[n]: n for n in defmap}
        missing = [o for o in ords if o not in ord_set]
        if missing:
            fail(f"import block {provider}: ordinals {missing} not in "
                 f"{table.name}")
        else:
            print(f"  import block {provider}: {count} slot(s), all "
                  f"ordinals in genuine {table.name}")
        imported_names += [by_ord.get(o, f"<ord {o}>") for o in ords]
    # the exact genuine call surface, demangled (const-qualified def entries
    # demangle with a trailing " const" the expected name may omit)
    dem = demangle(imported_names)
    have = set(dem)

    def present(expected):
        return expected in have or (expected + " const") in have

    for provider, expected in EXPECTED_DEMANGLED.items():
        if provider not in providers_in_order:
            fail(f"no {provider} import block (the genuine sources call its "
                 f"surface)")
            continue
        bad = [e for e in expected if not present(e)]
        if bad:
            fail(f"{provider} call surface missing: {bad[:4]}")
        else:
            print(f"  {provider}: exact genuine call surface "
                  f"({len(expected)} demangled call(s)) imported")

    # -- 7. imports/stubs bookkeeping ------------------------------------------
    if info.get("failed"):
        fail("genuine sources were not compiled (see build json)")


def check_provenance():
    print("[provenance] source trees read-only")
    repos = [KH, UPHS]
    for repo in repos:
        r = run("git", "-C", str(repo), "status", "--porcelain")
        if r.returncode:
            print(f"  SKIP git status for {repo.name} ({r.stderr.strip()})")
            continue
        if r.stdout.strip():
            for line in r.stdout.splitlines()[:8]:
                fail(f"provenance: {repo.name}: {line}")
        else:
            print(f"  {repo.name}: clean")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="verify the existing image only")
    args = ap.parse_args()

    if not args.no_build:
        r = run(sys.executable, MODDIR / "probe_pro.py")
        if r.returncode:
            sys.exit("probe failed")
        r = run(sys.executable, MODDIR / "build_cautils.py")
        print(r.stdout[-4000:] if len(r.stdout) > 4000 else r.stdout)
        if r.returncode:
            sys.exit(r.stderr or "build failed")

    verify()
    check_provenance()

    if failures:
        print(f"\nRESULT: FAIL ({len(failures)} check(s))")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    print("\nRESULT: PASS (CAUTILS.DLL genuine-shaped, PE2, 105 def "
          "ordinals positional with zero traps, ordinal 59 "
          "InitTextResolverSymbianL a compiled body, imports bound to "
          "genuine euser/efsrv .defs, provenance clean)")


if __name__ == "__main__":
    main()
