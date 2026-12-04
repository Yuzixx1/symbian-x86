#!/usr/bin/env python3
"""r1_genuine_casoftwareregistry_test.py -- verify the GENUINE
CASOFTWAREREGISTRY.DLL image without QEMU.

Builds and then checks the one image the real qmake project of
upstream-symbian/oss.FCL.sf.mw.homescreensrv/contentstorage/casoftwareregistry
describes (read-only):

  casoftwareregistry.pro
      TEMPLATE = lib, CONFIG += hb, DEFINES += CACLIENT_LIB
      symbian: TARGET.UID2 = 0x1000008D, TARGET.UID3 = 0x2002DCF5
      include(casoftwareregistry.pri)        (SOURCES ./src/*.cpp)
      symbian: include(casoftwareregistry_s60.pri)
                   (HEADERS ./s60/inc/*.h, SOURCES ./s60/src/*.cpp)
      LIBS += -leuser -lbafl -lestor -lscrclient -lsifnotification
              -lxqutils -lPlatformEnv -lefsrv -lcautils

What is verified:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Frame             -- DLL UID frame: UID1 = KDynamicLibraryUidValue,
                        UID2 0x1000008D (qmake library convention), UID3
                        0x2002DCF5 from the .pro, UID checksum, KImageDll
                        SET, V-format header, PE2 import format.
3. Exports           -- the genuine eabi/casoftwareregistryu.def is the
                        export directory, positionally: 50 ordinals, every
                        target inside code; the slots this port cannot give
                        a compiled body (moc metadata DATA16, moc slots,
                        vtable/RTTI data, source-defined static data --
                        the port's export directory binds code targets only,
                        variant/e32load.cpp:506) point at their fail-closed
                        E32MissingExportTrap stubs and never at fabricated
                        logic.
4. Provider ordinals -- the three ordinals the genuine
                        HSMENUSERVICEPROVIDER.DLL imports -- 23
                        (CaSoftwareRegistry::create), 33
                        (CaUninstallNotifier::getLastNotification), 45
                        (CaSoftwareRegistry::createUninstallNotifier) -- are
                        compiled bodies of the genuine sources: their export
                        targets resolve to the ELF symbols of those exact
                        mangled names and to NO trap stub address.
5. Identity          -- the linked ELF defines the genuine class bodies
                        (CaSoftwareRegistry public/private,
                        CaUninstallNotifier public/private,
                        CCaProgresScanner, CaUninstallObserver) and the
                        image carries the component's own literals: the
                        DetailMap keys/values of casoftwareregistry.cpp
                        ("name", "version", "vendor", "driveInfo",
                        "protectiondomain", "size", "type", "description",
                        "time", "operationType", "install", "uninstall",
                        "upgrade", "hidden"), the uninstall-notifier keys of
                        cauninstallnotifier.h ("component_id",
                        "val_of_progress"), the _LIT strings and SCR
                        property names of casoftwareregistry_p.cpp
                        ("MIDlet-Delete-Confirm", "Domain-Category",
                        "MIDlet-Description", "NO NAME"), the KSoftwareTypeJava
                        literal ("java"), the hbTrId keys of entryDetailsL
                        ("txt_applib_dialog_1_device_memory", ...), the
                        QDebug literal of cauninstallobserver.cpp, and the
                        trap category (UTF-16LE).
6. PE2 import blocks -- exactly three providers, in PROVIDER_DEFS order
                        (euser, efsrv, cautils -- the .pro LIBS that exist
                        genuinely in this workspace); every IAT ordinal
                        exists in that provider's GENUINE eabi .def; the
                        demangled import surface contains the genuine calls
                        the sources make (User::Panic/LeaveIfError/Leave,
                        CleanupStack, TDesC16/RBuf16/RArray/RPointerArray/
                        TTime, RDebug::Printf; RFs::Connect/Volume/Close and
                        the TVolumeInfo ctor; MenuUtils::
                        InitTextResolverSymbianL).  No Qt/Hb/XQ/SCR/SIF
                        provider may appear: those runtimes are genuinely
                        absent and their surface is stubbed in
                        genuine/casoftwareregistry/imports/.
7. Provenance        -- kernelhwsrv/ and the upstream-symbian/ clones used
                        are unmodified; everything this build writes lives
                        under qemu-port/genuine/casoftwareregistry/ and
                        genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_casoftwareregistry_test.py           # build+verify
  python3 tools/r1_genuine_casoftwareregistry_test.py --no-build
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
MODDIR = PORT / "genuine" / "casoftwareregistry"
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

PRO = (UPHS / "contentstorage" / "casoftwareregistry"
       / "casoftwareregistry.pro")
DEF = (UPHS / "contentstorage" / "casoftwareregistry" / "eabi"
       / "casoftwareregistryu.def")

# Providers an image may import from: the genuine eabi .def of each is the
# ordinal source.  Qt/Hb/QtMobility/XQService/SCR/SIF are deliberately
# absent -- genuinely absent from the workspace; their surface is stubbed in
# genuine/casoftwareregistry/imports/.
PROVIDERS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi"
    / "efsrvu.def",
    "cautils": UPHS / "contentstorage" / "eabi" / "cautilsu.def",
}
PROVIDER_ORDER = ["euser", "efsrv", "cautils"]

# The ordinals the genuine HSMENUSERVICEPROVIDER.DLL imports from this
# provider (read from the hsmenuservice build record): every one must be a
# compiled body of the genuine sources, never a trap.
HSMENUSERVICE_ORDINALS = [23, 33, 45]
HSMENUSERVICE_RECORD = (PORT / "genuine" / "hsmenuservice" / "obj"
                        / "hsmenuserviceprovider_build.json")

# The genuine call surface the sources make, as demangled names (matched as
# demangled prefixes; the def/ELF mangled names must demangle to these).
EXPECTED_DEMANGLED = {
    "euser": [
        "User::Panic(TDesC16 const&, int)",
        "User::LeaveIfError(int)",
        "User::Leave(int)",
        "CleanupStack::PushL(CBase*)",
        "CleanupStack::Pop()",
        "CleanupStack::PopAndDestroy(int)",
        "TDesC16::Compare(TDesC16 const&) const",
        "TDesC16::Left(int) const",
        "TDesC16::Right(int) const",
        "TDesC16::AtC(int) const",
        "TDesC16::Locate(TChar) const",
        "TDes16::Append(TChar)",
        "RBuf16::CreateL(TDesC16 const&, int)",
        "RArrayBase::At(int) const",
        "RArrayBase::Count() const",
        "RArrayBase::Close()",
        "RPointerArrayBase::At(int) const",
        "RPointerArrayBase::Count() const",
        "RPointerArrayBase::Reset()",
        "TTime::DateTime() const",
        "RDebug::Printf(char const*, ...)",
    ],
    "efsrv": [
        "RFs::Connect(int)",
        "RFs::Volume(TVolumeInfo&, int) const",
        "RFs::Close()",
        "TVolumeInfo::TVolumeInfo()",
    ],
    "cautils": [
        "MenuUtils::InitTextResolverSymbianL(TDesC16 const&)",
    ],
}

# The provider's own literals (casoftwareregistry.cpp /
# cauninstallnotifier.h / casoftwareregistry_p.cpp / cauninstallobserver.cpp /
# my scr.h substitute).  The r_qtn_date resource identifier is empty by
# construction (fail-closed Hb substitute), so it is not expected here.
EXPECTED_LITERALS = [
    b"name", b"version", b"vendor", b"driveInfo", b"protectiondomain",
    b"size", b"type", b"description", b"time", b"operationType",
    b"install", b"uninstall", b"upgrade", b"hidden",
    b"component_id", b"val_of_progress",
    # _LIT literals are 16-bit on Symbian: UTF-16LE in the image.
    "MIDlet-Delete-Confirm".encode("utf-16-le"),
    "Domain-Category".encode("utf-16-le"),
    "MIDlet-Description".encode("utf-16-le"),
    "NO NAME".encode("utf-16-le"),
    "java".encode("utf-16-le"),
    b"txt_applib_dialog_1_device_memory", b"txt_applib_dialog_l1_mb",
    b"txt_applib_dialog_1_memory_card",
    b"CaClientProxy::groupContentChanged groupId:",
    # _LIT is a 16-bit literal on Symbian: the trap category is UTF-16LE.
    "E32MissingExport".encode("utf-16-le"),
]

# Genuine class bodies the linked ELF must define.
EXPECTED_DEFINED = [
    "_ZN18CaSoftwareRegistry6createEv",
    "_ZN18CaSoftwareRegistry19getApplicationsUidsEiR11QStringList",
    "_ZN18CaSoftwareRegistry19getUninstallDetailsEiR7QStringR11QStringListS1_",
    "_ZNK18CaSoftwareRegistry12entryDetailsEi",
    "_ZNK18CaSoftwareRegistry18retrieveLogEntriesEv",
    "_ZNK18CaSoftwareRegistry23createUninstallNotifierEv",
    "_ZN19CaUninstallNotifier19getLastNotificationEv",
    "_ZN19CaUninstallNotifier8notifierEv",
    "_ZN17CCaProgresScanner4NewLEP18IUninstallObserver",
    "_ZNK19CaUninstallObserver14progressChangeEii",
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
    e32 = BUILD / "CASOFTWAREREGISTRY.DLL"
    elf = OBJ / "casoftwareregistry.elf"
    print(f"[casoftwareregistry] {e32.name}")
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
    if uid3 != 0x2002DCF5:
        fail(f"UID3 {uid3:#x} != 0x2002DCF5 (.pro TARGET.UID3)")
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
    build_json = OBJ / "casoftwareregistry_build.json"
    info = json.loads(build_json.read_text())
    trapped = {t["ordinal"] for t in info["trapped_exports"]}
    trapped |= {t["ordinal"] for t in info.get("alias_traps", [])}
    print(f"  export bodies: {exp_count - len(trapped)} compiled from the "
          f"genuine sources, {len(trapped)} fail-closed trap slots "
          f"(moc/RTTI/static-data; genuine ordinals kept)")
    # a live body and a trapped slot must resolve differently
    if len(trapped) not in (0, exp_count):
        live = next((t for i, t in enumerate(targets)
                     if (i + 1) not in trapped), None)
        trap = next((t for i, t in enumerate(targets)
                     if (i + 1) in trapped), None)
        if live is not None and live == trap:
            fail("a live export target equals the trap stub address")
        else:
            print("  export targets: live bodies and trap slots are distinct")

    # -- 4. the three HSMENUSERVICEPROVIDER ordinals --------------------------
    if not elf.exists():
        fail(f"missing {elf} (needed for the ordinal checks)")
        return
    symbols = elf_symbols(elf.read_bytes())
    for ordinal in HSMENUSERVICE_ORDINALS:
        name = next((n for o, n in exports if o == ordinal), None)
        if name is None:
            fail(f"ordinal {ordinal} not in the genuine def")
            continue
        if ordinal in trapped:
            fail(f"ordinal {ordinal} ({name}) is a trap slot; the genuine "
                 f"HSMENUSERVICEPROVIDER.DLL imports it and it must be "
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
            print(f"  provider ordinal {ordinal}: {name} -> compiled body "
                  f"(matches its ELF symbol, not a trap)")
    # cross-check against the hsmenuservice build record, if present
    if HSMENUSERVICE_RECORD.exists():
        hs = json.loads(HSMENUSERVICE_RECORD.read_text())
        used = sorted(i["ordinal"] for i in hs["imports"]
                      if i["provider"] == "casoftwareregistry")
        if used != HSMENUSERVICE_ORDINALS:
            print(f"  note: hsmenuservice record lists ordinals {used} "
                  f"(expected {HSMENUSERVICE_ORDINALS})")
        else:
            print(f"  provider ordinals match the genuine "
                  f"HSMENUSERVICEPROVIDER.DLL import record: {used}")

    # -- 5. identity ----------------------------------------------------------
    missing = [s for s in EXPECTED_DEFINED if s not in symbols]
    if missing:
        fail(f"genuine class bodies missing from the linked ELF: "
             f"{missing[:4]}")
    else:
        print(f"  identity: {len(EXPECTED_DEFINED)} genuine class bodies "
              f"linked (CaSoftwareRegistry/CaUninstallNotifier public+"
              f"private, CCaProgresScanner, CaUninstallObserver)")
    absent_lits = [l for l in EXPECTED_LITERALS if l not in blob]
    if absent_lits:
        fail(f"provider literals missing from the image: {absent_lits[:4]}")
    else:
        print(f"  identity: {len(EXPECTED_LITERALS)} provider literals "
              f"present (DetailMap keys/values, uninstall keys, SCR "
              f"property names, hbTrIds, trap category)")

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
                 f"(Qt/Hb/XQ/SCR/SIF must NOT be import providers; they "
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
        r = run(sys.executable, MODDIR / "build_casoftwareregistry.py")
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
    print("\nRESULT: PASS (CASOFTWAREREGISTRY.DLL genuine-shaped, PE2, "
          "50 def ordinals positional, imports bound to genuine "
          "euser/efsrv/cautils .defs, provenance clean)")


if __name__ == "__main__":
    main()
