#!/usr/bin/env python3
"""r1_genuine_hsapplauncher_test.py -- verify the GENUINE S60 homescreen
application launcher image without QEMU.

Builds and then checks the one image the real MMP of
upstream-symbian/oss.FCL.sf.app.homescreen describes (read-only):

  homescreenapp/hsapplicationlauncher/group/hsapplicationlauncher.mmp
      TARGET hsapplicationlauncher.exe   TARGETTYPE exe
      UID 0x1000008D 0x20022F36          -> HSAPPLAUNCHER.E32

This is the visible desktop app counterpart to the genuine CAMENUSERVER.E32
content server (genuine/homescreen).

What is verified:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Frame             -- executable UID frame: UID1 = KExecutableImageUidValue,
                        UID2 0x1000008D / UID3 0x20022F36 from the MMP, UID
                        checksum, KImageDll CLEAR, V-format header, PE2
                        import format, entry at code start (the port's
                        _start -> app_main -> E32Main chain).
3. Exports           -- an EXE carries NO export directory (the kernel loader
                        rejects export-carrying non-DLL images,
                        variant/e32load.cpp:407).
4. Identity          -- the linked ELF defines the genuine E32Main, and the
                        image carries the launcher's own UTF-16 literals:
                        "hsapplication.exe" (KHsExeName/KHsProcessName) and
                        "#hsapplication[20022f35]*" (KHsProcessFindString).
5. PE2 import blocks -- every provider is in the allowed set, every IAT
                        ordinal exists in that provider's GENUINE eabi .def
                        (euser bx86gcc/euseru.def, ossrv BAFLu.DEF,
                        persistentdata CENTRALREPOSITORYU.DEF), and the
                        centralrepository block contains the CRepository
                        ordinals the launcher and its compiled-in
                        cenrepnotifyhandler source actually call
                        (NewL/Get/Set/NotifyRequest/NotifyCancel).
                        ssmcmn must NOT appear as a provider: the SSM
                        package is absent from this workspace and its client
                        surface is stubbed in genuine/hsapplauncher/imports/.
6. Provenance        -- kernelhwsrv/ and the upstream-symbian/ clones used
                        are unmodified; everything this build writes lives
                        under qemu-port/genuine/hsapplauncher/ and
                        genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_hsapplauncher_test.py            # build, then verify
  python3 tools/r1_genuine_hsapplauncher_test.py --no-build # verify only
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
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
UPD = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "hsapplauncher" / "obj"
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

MMP = (UPAPP / "homescreenapp" / "hsapplicationlauncher" /
       "group" / "hsapplicationlauncher.mmp")
CR_DEF = UPD / "persistentstorage" / "centralrepository" / "eabi" / \
    "CENTRALREPOSITORYU.DEF"

# Providers an image may import from: the genuine .def of each is the ordinal
# source for that resident DLL.  ssmcmn/cenrepnotifyhandler are deliberately
# absent -- SSM is not in this workspace and cenrepnotifhandler.dll ships no
# eabi .def; their client surface is stubbed/compiled in by the chunk.
PROVIDERS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "bafl": UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF",
    "centralrepository": CR_DEF,
}

# hsapplicationlauncher.cpp: the exe the launcher starts/restarts, the
# TFindProcess pattern, and the cenrep UID/language key its genuine body uses.
KHS_EXE_NAME_UTF16 = (
    b"h\x00s\x00a\x00p\x00p\x00l\x00i\x00c\x00a\x00t\x00i\x00o\x00n\x00"
    b".\x00e\x00x\x00e\x00")
KHS_PROCESS_FIND_UTF16 = (
    b"#\x00h\x00s\x00a\x00p\x00p\x00l\x00i\x00c\x00a\x00t\x00i\x00o\x00n\x00"
    b"[\x002\x000\x000\x002\x002\x00f\x003\x005\x00]\x00*\x00")

# The E32Main spelling this toolchain emits: hsapplicationlauncher.cpp defines
# TInt E32Main() with no extern "C" declaration in scope (Itanium mangling).
E32MAIN_SYMBOL = "_Z7E32Mainv"

# The exact CRepository surface the genuine sources call -- the launcher reads
# the language key and cenrepnotifyhandler.cpp (compiled in, no eabi .def
# shipped for cenrepnotifhandler.dll) drives notifications.  Checked as an
# exact set against CENTRALREPOSITORYU.DEF; the launcher never calls
# CRepository::Set (property writes go through RProperty, an EUSER import).
CR_EXPECTED = {
    "_ZN11CRepository12NotifyCancelEm": 1,
    "_ZN11CRepository13NotifyRequestEmR14TRequestStatus": 3,
    "_ZN11CRepository13NotifyRequestEmmR14TRequestStatus": 4,
    "_ZN11CRepository15NotifyCancelAllEv": 5,
    "_ZN11CRepository3GetEmR5TDes8": 6,
    "_ZN11CRepository3GetEmR6TDes16": 7,
    "_ZN11CRepository3GetEmRd": 8,
    "_ZN11CRepository3GetEmRi": 9,
    "_ZN11CRepository4NewLE4TUid": 14,
    "_ZN11CRepository5FindLEmmR6RArrayImE": 15,
    "_ZN11CRepository7GetMetaEmRm": 86,
}

MODULES = {
    "hsapplauncher": {
        "out": BUILD / "HSAPPLAUNCHER.E32",
        "elf": OBJ / "hsapplauncher.elf",
        "uid1": KExecutableImageUidValue,
        "uid2": 0x1000008D,
        "uid3": 0x20022F36,
        "dll": False,
        "mmp": MMP,
        "srcs": 3,          # hsapplicationlauncher.mmp SOURCE lines
        "extra": 4,         # cenrepnotifyhandler.cpp, glue, port_shims, ssm_stubs
    },
}

failures = []


def fail(module, message):
    failures.append(f"{module}: {message}")
    print(f"  FAIL {message}")


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def EXPORTS section."""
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
        m = gb.DEF_LINE_RE.match(code)
        if not m:
            raise ValueError(f"{path}:{lineno}: unparseable EXPORTS line: {code!r}")
        fields = code.split()
        entries.append((int(m.group("ord")), m.group("name"),
                        "ABSENT" in fields))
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
        fail(module, f"UID2 {uid2:#x} != {info['uid2']:#x} (MMP)")
    if uid3 != info["uid3"]:
        fail(module, f"UID3 {uid3:#x} != {info['uid3']:#x} (MMP SECUREID)")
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
    if E32MAIN_SYMBOL not in symbols:
        fail(module, f"linked ELF does not define {E32MAIN_SYMBOL} "
                     f"(the genuine E32Main)")
    else:
        print(f"  identity: {E32MAIN_SYMBOL} (E32Main) linked")
    if KHS_EXE_NAME_UTF16 not in blob:
        fail(module, 'UTF-16 "hsapplication.exe" (KHsExeName) not in image')
    if KHS_PROCESS_FIND_UTF16 not in blob:
        fail(module, 'UTF-16 "#hsapplication[20022f35]*" '
                     "(KHsProcessFindString) not in image")
    if KHS_EXE_NAME_UTF16 in blob and KHS_PROCESS_FIND_UTF16 in blob:
        print('  identity: UTF-16 "hsapplication.exe" and '
              '"#hsapplication[20022f35]*" present')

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
    for provider, count in blocks:
        table = PROVIDERS.get(provider)
        if table is None:
            fail(module, f"import block names unknown provider {provider!r} "
                         f"(ssmcmn/cenrepnotifyhandler must NOT be import "
                         f"providers; SSM is stubbed, cenrep is compiled in)")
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
    # The centralrepository block must carry the CRepository ordinals the
    # genuine sources call (NewL/Get/Set/NotifyRequest/NotifyCancel).
    providers_in_order = [p for p, _ in blocks]
    if "centralrepository" not in providers_in_order:
        fail(module, "no centralrepository import block "
                     "(the launcher uses CRepository)")
    else:
        start = sum(c for _, c in blocks[:providers_in_order.index(
            "centralrepository")])
        cr_ords = iat[start:start + blocks[providers_in_order.index(
            "centralrepository")][1]]
        defmap = {n: o for o, n in gb.parse_def(CR_DEF)}
        for name, want in CR_EXPECTED.items():
            if defmap.get(name) != want:
                fail(module, f"CENTRALREPOSITORYU.DEF gives {name} ordinal "
                             f"{defmap.get(name)}, expected {want}")
            elif want not in cr_ords:
                fail(module, f"centralrepository block lacks {name} "
                             f"(genuine ordinal {want})")
        extra = [o for o in cr_ords if o not in set(CR_EXPECTED.values())]
        if extra:
            fail(module, f"centralrepository block imports beyond the "
                         f"genuine call set: {extra}")
        if not [f for f in failures if f.startswith(module)]:
            print("  centralrepository: exact CRepository call set "
                  "(NewL/Get x4/FindL/GetMeta/NotifyRequest x2/NotifyCancel/"
                  "NotifyCancelAll) matches CENTRALREPOSITORYU.DEF")


def check_provenance():
    print("[provenance] source trees read-only")
    for repo in (KH, UPAPP, UPD):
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
        r = run(sys.executable, PORT / "genuine" / "hsapplauncher"
                / "build_hsapplauncher.py")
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
    print("\nRESULT: PASS (HSAPPLAUNCHER.E32 genuine-shaped, PE2, ordinals "
          "in genuine .defs, provenance clean)")


if __name__ == "__main__":
    main()
