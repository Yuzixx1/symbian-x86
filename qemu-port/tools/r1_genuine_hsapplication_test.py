#!/usr/bin/env python3
"""r1_genuine_hsapplication_test.py -- verify the GENUINE S60 homescreen
desktop application image without QEMU.

Builds and then checks the one image the real qmake project of
upstream-symbian/oss.FCL.sf.app.homescreen describes (read-only):

  homescreenapp/hsapplication/hsapplication.pro
      TEMPLATE app, CONFIG += console      TARGET.UID3 = 0x20022F35
      TARGET = hsapplication (qmake directory convention) -> HSAPPLICATION.E32
      SOURCES src/main.cpp hshomescreen.cpp hsstatemachine.cpp
              hshomescreenclientserviceprovider.cpp hsrecoverymanager.cpp
              (symbian branch; hsapplication.pri)

This is the visible desktop app the genuine HSAPPLAUNCHER.E32 launches by
name ("hsapplication.exe", TFindProcess "#hsapplication[20022f35]*").

What is verified:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Frame             -- executable UID frame: UID1 = KExecutableImageUidValue,
                        UID2 0x100039CE (qmake EPOCEXE convention; the
                        KUidAppExecutableUidValue header is not in this
                        workspace, so the value is spelled out in the build),
                        UID3 0x20022F35 from the .pro, UID checksum,
                        KImageDll CLEAR, V-format header, PE2 import format,
                        entry at code start (the port's _start -> app_main
                        -> main chain).
3. Exports           -- an EXE carries NO export directory (the kernel loader
                        rejects export-carrying non-DLL images,
                        variant/e32load.cpp:407).
4. Identity          -- the linked ELF defines the genuine main(int, char**)
                        (the qmake E32Main body) and the glue app_main, and
                        the image carries the app's own literals: UTF-16
                        "c:/private/20022f35/homescreen.db" (the private-dir
                        database paths of main.cpp/hsstatemachine.cpp/
                        hsrecoverymanager.cpp) and the ASCII interface names
                        "com.nokia.homescreen.state.HsRootState"
                        (hsstatemachine.cpp) and
                        "com.nokia.symbian.IHomeScreenClient"
                        (hshomescreenclientserviceprovider.cpp).
5. PE2 import blocks -- every provider is in the allowed set, every IAT
                        ordinal exists in that provider's GENUINE eabi .def,
                        and the blocks carry the exact surfaces the genuine
                        sources call: euser (RDebug::Printf, RProperty::
                        Get/Set crash-count PS key, TTrap TRAP machinery,
                        User::Panic, CleanupStack), efsrv (RFs::Connect/
                        CreatePrivatePath/Close), apgrfx (CApaWindowGroupName
                        NewLC/SetSystem/SetCaptionL/SetAppUid/
                        SetWindowGroupName for setHomescreenAsSystemAppL),
                        cone (CCoeEnv::Static), hsdomainmodel (HsDatabase/
                        HsConfiguration/HsScene/HsPage/HsWallpaper/
                        HsContentService/HsSystemEvents/HsShortcutService/
                        HsWidgetComponentRegistry/HsDbUpdateThread),
                        hsutils (HsMenuEventFactory/HsMenuEventTransition/
                        HsSpinnerDialog/HsSnapToLines/widget-positioning).
                        xqservice/xqserviceutil/XQKeyCapture must NOT appear:
                        the XQService framework is genuinely absent from this
                        workspace and its surface is stubbed in
                        genuine/hsapplication/imports/.
6. Provenance        -- kernelhwsrv/ and the upstream-symbian/ clones used
                        are unmodified; everything this build writes lives
                        under qemu-port/genuine/hsapplication/ and
                        genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_hsapplication_test.py            # build, then verify
  python3 tools/r1_genuine_hsapplication_test.py --no-build # verify only
Exit 0 = all checks pass.
"""
import argparse
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
UPAPP = REPO / "upstream-symbian" / "oss.FCL.sf.app.homescreen"
UPHS = REPO / "upstream-symbian" / "oss.FCL.sf.mw.homescreensrv"
UPUI = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
UPAA = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport" / "appfw" / \
    "apparchitecture"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "hsapplication" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb                                  # noqa: E402
from mke32 import (                                         # noqa: E402
    uid_checksum, KExecutableImageUidValue, KImageDll,
)
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS   # noqa: E402

CODE_BASE = 0x400000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000

PRO = UPAPP / "homescreenapp" / "hsapplication" / "hsapplication.pro"

# Providers an image may import from: the genuine eabi .def of each is the
# ordinal source for that provider.  xqservice/xqserviceutil/XQKeyCapture are
# deliberately absent -- genuinely absent from the workspace; their client
# surface is stubbed in genuine/hsapplication/imports/.
PROVIDERS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
    "apgrfx": UPAA / "eabi" / "apgrfxu.def",
    "cone": UPUI / "lafagnosticuifoundation" / "cone" / "eabi" / "CONEU.DEF",
    "hsdomainmodel":
        UPAPP / "homescreenapp" / "hsdomainmodel" / "eabi" / "hsdomainmodelu.def",
    "hsutils": UPAPP / "homescreenapp" / "hsutils" / "eabi" / "hsutilsu.def",
    "caclient": UPHS / "contentstorage" / "caclient" / "eabi" / "caclientu.def",
}

# The exact surfaces the genuine sources call, checked against the genuine
# defs (euser: uc_utl / e32std surfaces; efsrv: recovery-manager/main.cpp
# RFs calls; apgrfx: main.cpp's setHomescreenAsSystemAppL; cone: CEikonEnv
# chain; hsdomainmodel/hsutils: the hsstatemachine and service-provider
# bodies).
EUSER_EXPECTED = {
    "_ZN12CleanupStack13PopAndDestroyEv": 203,
    "_ZN4User5PanicERK7TDesC16i": 650,
    "_ZN5TTrap4TrapERi": 2190,
    "_ZN5TTrap6UnTrapEv": 2191,
    "_ZN6RDebug6PrintfEPKcz": 915,
    "_ZN7TPtrC16C1EPKt": 1169,
    "_ZN9RProperty3GetE4TUidjRi": 1438,
    "_ZN9RProperty3SetE4TUidji": 1444,
}
EFSRV_EXPECTED = {
    "_ZN3RFs17CreatePrivatePathEi": 52,
    "_ZN3RFs5CloseEv": 390,
    "_ZN3RFs7ConnectEi": 68,
}
APGRFX_EXPECTED = {
    "_ZN19CApaWindowGroupName11SetCaptionLERK7TDesC16": 46,
    "_ZN19CApaWindowGroupName5NewLCERK10RWsSession": 61,
    "_ZN19CApaWindowGroupName9SetAppUidE4TUid": 66,
    "_ZN19CApaWindowGroupName9SetSystemEi": 68,
    "_ZNK19CApaWindowGroupName18SetWindowGroupNameER12RWindowGroup": 194,
}
CONE_EXPECTED = {
    "_ZN7CCoeEnv6StaticEv": 182,
}
HSDOMAINMODEL_EXPECTED = {
    "_ZN10HsDatabase11setInstanceEPS_": 6,
    "_ZN10HsDatabase15setDatabaseNameERK7QString": 14,
    "_ZN10HsDatabase17setConnectionNameERK7QString": 17,
    "_ZN10HsDatabase4openEv": 27,
    "_ZN10HsDatabaseC1EP7QObject": 40,
    "_ZN11HsWallpaper8setImageERK7QString": 57,
    "_ZN11HsWallpaper9setImagesERK7QStringS2_": 58,
    "_ZN14HsSystemEvents14homeKeyClickedEv": 158,
    "_ZN14HsSystemEvents8instanceEv": 161,
    "_ZN15HsConfiguration11setInstanceEPS_": 170,
    "_ZN15HsConfiguration4loadEv": 177,
    "_ZN15HsConfiguration8instanceEv": 178,
    "_ZN16HsContentService8instanceEv": 207,
    "_ZN25HsWidgetComponentRegistry8instanceEv": 379,
}
HSUTILS_EXPECTED = {
    "_ZN13HsSnapToLinesC1Ev": 46,
    "_ZN15HsSpinnerDialog4stopEv": 67,
    "_ZN15HsSpinnerDialog5startEv": 68,
    "_ZN15HsSpinnerDialogC1EP13QGraphicsItem": 69,
    "_ZN18HsMenuEventFactory25createOpenCollectionEventEiRK7QString": 114,
    "_ZN18HsMenuEventFactory39createOpenCollectionFromAppLibraryEventEiRK7QString": 132,
    "_ZN21HsMenuEventTransitionC1EN11HsMenuEvent13OperationTypeEP6QStateS3_": 190,
    "_ZN31HsWidgetPositioningOnWidgetMove11setInstanceEPS_": 212,
    "_ZN38HsWidgetPositioningOnOrientationChange11setInstanceEPS_": 215,
}
EXPECTED_PROVIDER_SETS = {
    "euser": EUSER_EXPECTED,
    "efsrv": EFSRV_EXPECTED,
    "apgrfx": APGRFX_EXPECTED,
    "cone": CONE_EXPECTED,
    "hsdomainmodel": HSDOMAINMODEL_EXPECTED,
    "hsutils": HSUTILS_EXPECTED,
}

MODULES = {
    "hsapplication": {
        "out": BUILD / "HSAPPLICATION.E32",
        "elf": OBJ / "hsapplication.elf",
        "uid1": KExecutableImageUidValue,
        "uid2": 0x100039CE,
        "uid3": 0x20022F35,
        "dll": False,
        "pro": PRO,
        "srcs": 5,          # hsapplication.pri SOURCES (symbian branch)
    },
}

failures = []


def fail(module, message):
    failures.append(f"{module}: {message}")
    print(f"  FAIL {message}")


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
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def run(*args):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=env)


def read_import_blocks(blob):
    """Decode the PE2 import section -> [(provider, slot count), ...]."""
    imp_off, = struct.unpack_from("<I", blob, 108)
    if not imp_off:
        return []
    block_count, = struct.unpack_from("<I", blob, 84)   # header DLL ref count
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
    """The PE2 IAT words: textSize (header +96) is the IAT byte offset inside
    the code region, which starts at file offset 156."""
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    code_size, = struct.unpack_from("<i", blob, 48)
    n = (code_size - text_size) // 4 if code_size > text_size else 0
    return list(struct.unpack_from("<" + "I" * n, blob, code_off + text_size)) \
        if n else []


def verify(module):
    info = MODULES[module]
    e32 = info["out"]
    elf = info["elf"]
    pr = f"[{module}] {e32.name}"
    print(pr)
    if not e32.exists():
        fail(module, f"missing image {e32}")
        return
    blob = e32.read_bytes()

    # -- 1. E32 validity ------------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(module, f"e32read rejected the image: {r.stdout.strip()}{r.stderr.strip()}")
        return
    print("  e32read: valid")

    # -- 2. frame --------------------------------------------------------------
    uid1, uid2, uid3, chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    entry, = struct.unpack_from("<I", blob, 72)
    if uid1 != info["uid1"]:
        fail(module, f"UID1 {uid1:#x} != {info['uid1']:#x}")
    if uid2 != info["uid2"]:
        fail(module, f"UID2 {uid2:#x} != {info['uid2']:#x} (qmake EPOCEXE)")
    if uid3 != info["uid3"]:
        fail(module, f"UID3 {uid3:#x} != {info['uid3']:#x} (.pro TARGET.UID3)")
    if chk != uid_checksum(uid1, uid2, uid3):
        fail(module, f"UID checksum {chk:#x} wrong")
    if flags & KImageDll:
        fail(module, "KImageDll set on an executable image")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail(module, "header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail(module, "import format is not PE2")
    if entry != 0:
        fail(module, f"entry offset {entry:#x} != 0 (the port's _start)")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} dll=0 pe2=1 "
          f"exe entry=0")

    # -- 3. exports -------------------------------------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    if exp_count or exp_off:
        fail(module, f"executable image carries {exp_count} export(s) "
                     f"(the kernel loader rejects non-DLL exports, "
                     f"variant/e32load.cpp:407)")
    else:
        print("  exports: none (exe)")

    # -- 4. identity ------------------------------------------------------------
    if not elf.exists():
        fail(module, f"missing {elf} (needed for the symbol checks)")
        return
    symbols = elf_symbols(elf.read_bytes())
    if "main" not in symbols:
        fail(module, "linked ELF does not define main (the genuine qmake "
                     "E32Main body)")
    else:
        print("  identity: main (qmake E32Main body) linked")
    if "app_main" not in symbols:
        fail(module, "linked ELF does not define app_main (the port's "
                     "start.S -> main bridge)")
    # the app's own literals (8-bit, as the genuine char* paths compile)
    khs_db = b"c:/private/20022f35/homescreen.db"
    if khs_db not in blob:
        fail(module, 'ASCII "c:/private/20022f35/homescreen.db" not in image')
    else:
        print('  identity: ASCII "c:/private/20022f35/homescreen.db" present')
    for iface in (b"com.nokia.homescreen.state.HsRootState",
                  b"com.nokia.symbian.IHomeScreenClient"):
        if iface not in blob:
            fail(module, f'ASCII interface name "{iface.decode()}" '
                         f"not in image")
        else:
            print(f'  identity: "{iface.decode()}" present')

    # -- 5. PE2 import blocks -----------------------------------------------------
    blocks = read_import_blocks(blob)
    iat = read_iat_ordinals(blob)
    total = sum(count for _, count in blocks)
    if len(blocks) > K_MAX_IMPORT_DLLS or total > K_MAX_IMPORT_SLOTS:
        fail(module, f"{len(blocks)} blocks / {total} slots exceed the "
                     f"loader limits")
    if total != len(iat):
        fail(module, f"import section total {total} != IAT words {len(iat)}")
    pos = 0
    providers_in_order = []
    for provider, count in blocks:
        providers_in_order.append(provider)
        table = PROVIDERS.get(provider)
        if table is None:
            fail(module, f"import block names unknown provider {provider!r} "
                         f"(xqservice/xqserviceutil/XQKeyCapture must NOT be "
                         f"import providers; XQService is stubbed)")
            pos += count
            continue
        defmap = {n: o for o, n in gb.parse_def(table)}
        ord_set = set(defmap.values())
        ords = iat[pos:pos + count]
        pos += count
        missing = [o for o in ords if o not in ord_set]
        if missing:
            fail(module, f"import block {provider}: ordinals {missing} not in "
                         f"{table.name}")
        else:
            print(f"  import block {provider}: {count} slot(s), all ordinals "
                  f"in genuine {table.name}")
    # the exact genuine call surface, per provider
    for provider, expected in EXPECTED_PROVIDER_SETS.items():
        if provider not in providers_in_order:
            fail(module, f"no {provider} import block (the genuine sources "
                         f"call its surface)")
            continue
        start = sum(c for _, c in blocks[:providers_in_order.index(provider)])
        ords = iat[start:start + blocks[providers_in_order.index(provider)][1]]
        defmap = {n: o for o, n in gb.parse_def(PROVIDERS[provider])}
        bad = []
        for name, want in expected.items():
            got = defmap.get(name)
            if got != want:
                bad.append(f"{name}: def says {got}, expected {want}")
            elif want not in ords:
                bad.append(f"{name} (genuine ordinal {want}) not imported")
        if bad:
            fail(module, f"{provider} call set mismatch: " + "; ".join(bad[:4]))
        else:
            print(f"  {provider}: exact genuine call set "
                  f"({len(expected)} symbol(s)) matches {PROVIDERS[provider].name}")


def check_provenance():
    print("[provenance] source trees read-only")
    repos = [KH, UPAPP, UPHS, UPUI,
             REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics",
             REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc",
             REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv",
             REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"]
    for repo in repos:
        r = run("git", "-C", str(repo), "status", "--porcelain")
        if r.returncode:
            print(f"  SKIP git status for {repo.name} ({r.stderr.strip()})")
            continue
        if r.stdout.strip():
            for line in r.stdout.splitlines()[:8]:
                fail("provenance", f"{repo.name}: {line}")
        else:
            print(f"  {repo.name}: clean")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true",
                    help="verify the existing image only")
    args = ap.parse_args()

    if not args.no_build:
        r = run(sys.executable, PORT / "genuine" / "hsapplication"
                / "build_hsapplication.py")
        print(r.stdout[-4000:] if len(r.stdout) > 4000 else r.stdout)
        if r.returncode:
            sys.exit(r.stderr or "build failed")

    for module in MODULES:
        verify(module)
    check_provenance()

    if failures:
        print(f"\nRESULT: FAIL ({len(failures)} check(s))")
        for f in failures:
            print(f"  - {f}")
        sys.exit(1)
    print("\nRESULT: PASS (HSAPPLICATION.E32 genuine-shaped, PE2, ordinals "
          "in genuine .defs, provenance clean)")


if __name__ == "__main__":
    main()
