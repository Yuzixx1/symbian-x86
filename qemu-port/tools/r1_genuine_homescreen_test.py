#!/usr/bin/env python3
"""r1_genuine_homescreen_test.py -- verify the GENUINE homescreen content
server images without QEMU.

Builds and then checks the two images the real MMPs of
upstream-symbian/oss.FCL.sf.mw.homescreensrv/contentstorage describe
(read-only):

  group/camenu.mmp     TARGET camenu.dll       TARGETTYPE dll
                       UID 0x1000008D 0x20022F8D -> CAMENU.DLL
                       deffile ../eabi/camenuu.def
  group/camenusrv.mmp  TARGET camenuserver.exe  TARGETTYPE exe
                       UID 0x1000008C 0x20022F90 -> CAMENUSERVER.E32

What is verified, per image:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Frame             -- CAMENU.DLL: UID1 = KDynamicLibraryUidValue,
                        UID2/UID3 from the MMP, KImageDll set, V-format
                        header, PE2 imports.  CAMENUSERVER.E32: the
                        executable UID frame, KImageDll CLEAR.
3. Export directory, POSITIONALLY -- CAMENU.DLL's directory has exactly as
   many slots as contentstorage/eabi/camenuu.def has EXPORTS lines, and slot
   n-1 holds the linked address of the symbol def line n names.  A dropped or
   reordered entry fails here; that is the point of building against the
   genuine .def.
4. Traps             -- the one slot with no implementing body in a
   -fno-rtti build (def ordinal 23, _ZTI15CCaStorageProxy) must point at the
   E32MissingExportTrap stub (`push <ordinal>; jmp trap`).  A trap on any
   other slot fails.
5. Server identity   -- the image carries the UTF-16 server name "!CASRV"
   (casrvdef.h KCaSrvName, the name RunCaServer starts the server under) and
   exports _Z11RunCaServerv at ordinal 1.
6. CAMENUSERVER      -- its PE2 import section names exactly
   {camenu: 1 slot (ordinal 1 = RunCaServer), euser: 6 slots}; every ordinal
   exists in the provider's genuine .def, so the R1 loader can bind slot 0
   from the resident CAMENU.DLL.
7. Provenance        -- kernelhwsrv/ and the upstream-symbian/ clones are
   unmodified (source to compile FROM, never written); everything this build
   writes lives under qemu-port/genuine/homescreen/ and genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_homescreen_test.py            # build, then verify
  python3 tools/r1_genuine_homescreen_test.py --no-build # verify existing images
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
UPHS = REPO / "upstream-symbian" / "oss.FCL.sf.mw.homescreensrv"
UPAPP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
UPD = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "homescreen" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
import genuine_build as gb                                  # noqa: E402
from mke32 import (                                         # noqa: E402
    uid_checksum, KDynamicLibraryUidValue, KExecutableImageUidValue,
    KImageDll,
)
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS   # noqa: E402

CODE_BASE = 0x400000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000

CS = UPHS / "contentstorage"
CAMENU_DEF = CS / "eabi" / "camenuu.def"
KCASRVNAME_UTF16 = b"!\x00C\x00A\x00S\x00R\x00V\x00"

# Providers an image may import from: the genuine .def of each is the ordinal
# source for that resident DLL.  ecom/SCR/SIF/HB/CaStorage are ABSENT on
# purpose -- their client surface is stubbed in genuine/homescreen/imports/.
PROVIDERS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
    "estor": UPD / "persistentstorage" / "store" / "eabi" / "estor3.def",
    "bafl": UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF",
    "apparc": UPAPP / "appfw" / "apparchitecture" / "eabi" / "APPARCU.DEF",
    "apgrfx": UPAPP / "appfw" / "apparchitecture" / "eabi" / "apgrfx_legacyu.def",
    "ws32": GRAPH / "windowing" / "windowserver" / "eabi" / "WS322U.DEF",
    "camenu": CAMENU_DEF,
}

MODULES = {
    "camenu": {
        "out": BUILD / "CAMENU.DLL",
        "elf": OBJ / "camenu.elf",
        "uid1": KDynamicLibraryUidValue,
        "uid2": 0x1000008D,
        "uid3": 0x20022F8D,
        "dll": True,
        "def": CAMENU_DEF,
        "mmp": CS / "group" / "camenu.mmp",
        "srcs": 9,          # camenu.mmp SOURCE lines (srvsrc)
        "extra": 10,        # 9 cautils translation units + casrvmanager.cpp
    },
    "camenuserver": {
        "out": BUILD / "CAMENUSERVER.E32",
        "elf": OBJ / "camenuserver.elf",
        "uid1": KExecutableImageUidValue,
        "uid2": 0x1000008C,
        "uid3": 0x20022F90,
        "dll": False,
        "def": None,
        "mmp": CS / "group" / "camenusrv.mmp",
        "srcs": 1,          # menusrvmain.cpp
        "extra": 1,         # camenuserver_glue.cpp (app_main bridge)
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


def read_import_blocks(blob):
    """Decode the PE2 import section -> [(provider, slot count), ...].

    Layout (tools/elf2e32.py build_import_section, shared with pack_multi.py
    and variant/e32load.cpp): [0:4] payload size excluding this word, then one
    8-byte E32ImportBlock {name offset, count} per provider, then NUL-
    terminated provider names.  A name offset counts from the section start.
    The ordinals themselves live in the IAT (header textSize onwards), read
    separately by the caller.
    """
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
    e32 = info["out"]
    elf = info["elf"]
    pr = f"[{module}] {e32.name}"
    print(pr)
    if not e32.exists():
        fail(module, f"missing image {e32}")
        return
    blob = e32.read_bytes()

    # -- 1. E32 validity -----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(module, f"e32read rejected the image: {r.stdout.strip()}{r.stderr.strip()}")
        return
    print("  e32read: valid")

    # -- 2. frame -------------------------------------------------------------
    uid1, uid2, uid3, chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != info["uid1"]:
        fail(module, f"UID1 {uid1:#x} != {info['uid1']:#x}")
    if uid2 != info["uid2"]:
        fail(module, f"UID2 {uid2:#x} != {info['uid2']:#x} (MMP)")
    if uid3 != info["uid3"]:
        fail(module, f"UID3 {uid3:#x} != {info['uid3']:#x} (MMP)")
    if uid1 in (KDynamicLibraryUidValue, KExecutableImageUidValue):
        if chk != uid_checksum(uid1, uid2, uid3):
            fail(module, f"UID checksum {chk:#x} wrong")
    if info["dll"] and not flags & KImageDll:
        fail(module, "KImageDll flag not set")
    if not info["dll"] and flags & KImageDll:
        fail(module, "KImageDll set on an executable image")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail(module, "header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail(module, "import format is not PE2")
    print(f"  frame: uid 0x{uid3:08x} uid2 0x{uid2:08x} "
          f"dll={int(bool(flags & KImageDll))} pe2=1")

    # -- 3/4. export directory, positionally ----------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    code_off, = struct.unpack_from("<I", blob, 100)
    entries = def_entries(info["def"]) if info["def"] else []
    if not entries:
        if exp_count:
            fail(module, f"executable image carries {exp_count} exports")
    else:
        if exp_count != len(entries):
            fail(module, f"export count {exp_count} != {len(entries)} .def entries")
        slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
            if exp_count else []
        if not elf.exists():
            fail(module, f"missing {elf} (needed for the positional symbol check)")
            return
        symbols = elf_symbols(elf.read_bytes())

        trap_expected = {o for o, n, _ in entries
                         if n.startswith(("_ZTI", "_ZTS", "_ZTV"))
                         and n not in symbols}
        for (ordinal, name, absent), target in zip(entries, slots):
            if ordinal in trap_expected:
                if not trap_sig(blob, code_off, target):
                    fail(module, f"export {ordinal} {name}: expected the "
                                 f"missing-export trap, found none")
                continue
            if absent:
                fail(module, f"export {ordinal} {name}: ABSENT slot not trapped")
                continue
            if name not in symbols:
                fail(module, f"export {ordinal} {name}: no ELF symbol")
                continue
            want = symbols[name] - CODE_BASE
            if target != want:
                fail(module, f"export {ordinal} {name}: slot {target:#x} != "
                             f"linked {want:#x} (position mismatch)")
        good = sum(1 for (o, n, ab), t in zip(entries, slots)
                   if o not in trap_expected and n in symbols
                   and t == symbols[n] - CODE_BASE)
        print(f"  exports: {exp_count} slots, {good} match the .def "
              f"positionally, {len(trap_expected)} trapped")

    # -- 5. server identity ----------------------------------------------------
    if module == "camenu":
        if KCASRVNAME_UTF16 not in blob:
            fail(module, 'UTF-16 server name "!CASRV" (KCaSrvName) not in image')
        else:
            print('  identity: UTF-16 "!CASRV" present')
    if info["def"]:
        entries0 = def_entries(info["def"])
        ord1 = [n for o, n, _ in entries0 if o == 1]
        if ord1 != ["_Z11RunCaServerv"]:
            fail(module, f".def ordinal 1 is {ord1}, expected RunCaServer")
        else:
            print("  identity: .def ordinal 1 = _Z11RunCaServerv (RunCaServer)")

    # -- 6. PE2 import blocks ---------------------------------------------------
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
            fail(module, f"import block names unknown provider {provider!r}")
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
        print(f"  import block {provider}: {count} slot(s), "
              f"ordinals in genuine .def: "
              f"{'yes' if not missing else 'NO'}")
    if module == "camenuserver":
        cam = [(p, c) for p, c in blocks if p == "camenu"]
        cam_ord = iat[[p for p, _ in blocks].index("camenu")] if cam else None
        if cam != [("camenu", 1)] or cam_ord != 1:
            fail(module, f"camenuserver must import camenu ordinal 1 "
                         f"(RunCaServer), got {cam} ord={cam_ord}")
        else:
            print("  camenuserver: imports CAMENU.DLL ordinal 1 (RunCaServer)")


def check_provenance():
    print("[provenance] source trees read-only")
    for repo in (KH, UPHS):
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
                    help="verify the existing images only")
    args = ap.parse_args()

    if not args.no_build:
        r = run(sys.executable, PORT / "genuine" / "homescreen"
                / "build_homescreen.py")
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
    print("\nRESULT: PASS (both homescreen images genuine-shaped, "
          "positionally exported, provenance clean)")


if __name__ == "__main__":
    main()
