#!/usr/bin/env python3
"""r1_genuine_aknnotify_test.py -- verify the GENUINE AKNNOTIFY.DLL image, no QEMU.

AKNNOTIFY.DLL is built from the unmodified upstream MMP source set
(uifw/AvKon/notifsrc/aknNotify.mmp: 16 sources, UID 0x1000008D/0x010f9a43,
DEFFILE AknNotify.DEF -> EABI/AknNotifyU.DEF).  It is the S60 global
notification / soft-notifier library used by AVKON and the homescreen.
AVKON.DLL does NOT compile these sources -- its MMP source set is disjoint --
so this chunk owns the genuine build rather than duplicating its exports.

Checks (image only, no QEMU, no full gate):
1. E32 validity -- tools/e32read.py (header/CRC/UID checksum/relocs/imports).
2. Frame -- UID1 KDynamicLibraryUidValue, UID2 0x1000008D, the MMP's UID3,
   KImageDll and PE2 import format.
3. Export directory POSITIONALLY against the genuine EABI .def: slot n-1 is
   the linked address of def line n's symbol (or an ordinal trap for an
   -fno-rtti typeinfo/vtable slot).
4. PE2 imports -- one block per resident genuine provider; EUSER/ESTOR
   ordinals exist in their genuine EABI .defs; block/slot counts fit limits.
5. Import stubs are confined to this chunk's imports/ and reported: the LBS
   (lbsposition.h) and sockets (in_sock.h) providers are genuinely absent
   from this workspace, as is Cone's FEP extension header (coeaip.h).
6. Provenance -- kernelhwsrv/ and upstream-symbian/ are untouched; no genuine
   notifsrc source was copied into this chunk (only symlinked for casefold).

Usage (from qemu-port/):
  python3 tools/r1_genuine_aknnotify_test.py            # build, then verify
  python3 tools/r1_genuine_aknnotify_test.py --no-build # verify existing image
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
NOTIFSRC = UP / "uifw" / "AvKon" / "notifsrc"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
BUILD = PORT / "genuine" / "build"
CHUNK = PORT / "genuine" / "aknnotify"
OBJ = CHUNK / "obj"
IMPORTS = CHUNK / "imports"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
from elf2e32 import K_MAX_IMPORT_SLOTS, K_MAX_IMPORT_DLLS   # noqa: E402
import genuine_build as gb                                  # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000
UID2 = 0x1000008D
UID3 = 0x010F9A43
DEF = UP / "uifw" / "AvKon" / "EABI" / "AknNotifyU.DEF"
MMP = NOTIFSRC / "aknNotify.mmp"

PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "estor": PDATA / "persistentstorage" / "store" / "eabi" / "estor3.def",
}

SOURCES = [
    "aknNotify.cpp", "AknPopupNotify.cpp", "AknSignalNotify.cpp",
    "AknBatteryNotify.cpp", "AknSmallIndicator.cpp", "AknGlobalNote.cpp",
    "AknGlobalListQuery.cpp", "AknSoftNotifier.cpp",
    "AknIncallBubbleNotify.cpp", "aknglobalmsgquery.cpp",
    "aknglobalconfirmationquery.cpp", "aknglobalprogressdialog.cpp",
    "AknSignalNotifyAddition.cpp", "AknGlobalListMsgQuery.cpp",
    "AknSDData.cpp", "akntrace.cpp",
]

# Genuine providers absent from this workspace's package set.  Only
# declaration-only headers live under imports/inc/; no logic is invented.
ABSENT_HEADER_PROVIDERS = ["lbsposition.h (LBS)", "in_sock.h (ESOCK)",
                           "coeaip.h (Cone FEP extension)"]

failures = []


def fail(message):
    failures.append(message)
    print(f"  FAIL {message}")


def run(*args):
    env = dict(__import__("os").environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=env)


def def_entries(path):
    """[(ordinal, name, absent)] from the genuine .def EXPORTS section."""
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
        if sec[1] != 2:
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def read_import_blocks(blob, block_count):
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
    opcode = blob[code_off + target]
    if opcode == 0x68:
        return blob[code_off + target + 5] == 0xE9
    if opcode == 0x6A:
        return blob[code_off + target + 2] == 0xE9
    return False


def provider_resident(provider):
    if provider == "euser":
        return (PORT / "EUSER.DLL").exists()
    return (BUILD / f"{provider.upper()}.DLL").exists()


def verify():
    e32 = BUILD / "AKNNOTIFY.DLL"
    elf = OBJ / "aknnotify.elf"
    print(f"[aknnotify] {e32.name}")
    if not e32.exists():
        fail(f"missing image {e32}")
        return None
    blob = e32.read_bytes()

    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(f"e32read rejected the image: {r.stdout.strip()}")
        return None
    print("  e32read: valid")

    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDYNAMIC_LIBRARY_UID:
        fail(f"UID1 {uid1:#x} != KDynamicLibraryUidValue")
    if uid2 != UID2:
        fail(f"UID2 {uid2:#x} != 0x{UID2:x}")
    if uid3 != UID3:
        fail(f"UID3 {uid3:#x} != 0x{UID3:08x} (MMP)")
    if not flags & KIMAGE_DLL:
        fail("KImageDll flag not set")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail("header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail("import format is not PE2")
    print(f"  frame: uid3 0x{uid3:08x} uid2 0x{uid2:08x} dll=1 pe2=1")

    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    entries = def_entries(DEF)
    if exp_count != len(entries):
        fail(f"export count {exp_count} != {len(entries)} .def entries")
    absent = {name for _, name, a in entries if a}
    slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
        if exp_count else []
    if not elf.exists():
        fail(f"missing {elf} (needed for the positional export check)")
        symbols = {}
    else:
        symbols = elf_symbols(elf.read_bytes())

    mismatched, trapped, trap_causes = [], [], {}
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
                mismatched.append((ordinal, name, "traps but is not ABSENT/RTTI/thunk"))
            else:
                trap_causes[reason] = trap_causes.get(reason, 0) + 1
            continue
        if name in symbols:
            if symbols[name] - CODE_BASE != target:
                mismatched.append((ordinal, name,
                                   f"slot {target:#x} != symbol "
                                   f"{symbols[name] - CODE_BASE:#x}"))
        else:
            mismatched.append((ordinal, name, "no ELF symbol for a non-trap slot"))
    for ordinal, name, why in mismatched[:8]:
        fail(f"export {ordinal} {name}: {why}")
    real = len(entries) - len(trapped)
    print(f"  exports: {len(entries)} slots, {real} implemented, "
          f"{len(trapped)} trapped (ABSENT: {len(absent)}; causes: "
          + ", ".join(f"{k} {v}" for k, v in sorted(trap_causes.items())) + ")")

    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        fail(f"{len(blocks)} import blocks > loader limit {K_MAX_IMPORT_DLLS}")
    bad = [p for p, _ in blocks if p not in PROVIDER_DEFS]
    if bad:
        fail(f"import block from an unknown provider: {bad}")
    notresident = [p for p, _ in blocks if not provider_resident(p)]
    if notresident:
        fail(f"import block from a non-resident provider: {notresident}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    if total and text_size < total * 4:
        fail("IAT does not fit inside textSize")
    ord_sets = {p: {o for o, _ in gb.parse_def(d)}
                for p, d in PROVIDER_DEFS.items()}
    iat_start = text_size
    idx = 0
    for provider, count in blocks:
        for k in range(count):
            ordinal, = struct.unpack_from("<I", blob,
                                          code_off + iat_start + 4 * (idx + k))
            if ordinal not in ord_sets.get(provider, set()):
                fail(f"{provider} ordinal {ordinal} not in genuine EABI def")
        idx += count
    print("  imports: " + ", ".join(f"{p}x{c}" for p, c in blocks))

    stubs_file = OBJ / "aknnotify_unknown.json"
    traps_file = OBJ / "aknnotify_traps.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    recorded = [t["name"] for t in
                json.loads(traps_file.read_text())["trapped"]] \
        if traps_file.exists() else []
    if sorted(recorded) != sorted(trapped):
        fail(f"traps.json names ({len(recorded)}) != image trap slots "
             f"({len(trapped)})")
    print(f"  port stubs ({len(stubs)}):")
    for sym in stubs:
        if "AppendFormatList" in sym:
            reason = ("va_list mangling: genuine EUSER exports the Pc form; "
                      "source calls PPa (trace-only, zero-return)")
        elif sym == "_ZdlPvj":
            reason = ("sized operator delete absent from genuine euseru.def "
                      "(same stub as genuine/eikalert)")
        else:
            reason = "no genuine provider for this symbol"
        print(f"    {sym} -- {reason}")
    print("  absent header providers (declaration-only stubs): " +
          ", ".join(ABSENT_HEADER_PROVIDERS))

    # All 16 genuine MMP sources compiled; no copied source in this chunk.
    missing_objs = [s for s in SOURCES
                    if not any(OBJ.glob(f"aknnotify_{Path(s).stem}_*.o"))]
    if missing_objs:
        fail(f"no object for MMP sources: {missing_objs}")
    copied = [p.name for p in (CHUNK / "inc").glob("*")
              if p.is_file() and not p.is_symlink() and p.suffix.lower() == ".cpp"]
    if copied:
        fail(f"genuine source copied into this chunk: {copied}")
    return {"exports": len(entries), "implemented": real, "trapped": len(trapped),
            "absent_in_def": len(absent), "imports": total,
            "providers": [p for p, _ in blocks], "stubs": len(stubs),
            "size": len(blob)}


def check_provenance():
    print("[provenance] read-only sources")
    for repo, label in ((KH, "kernelhwsrv"), (UP, "oss.FCL.sf.mw.classicui")):
        r = run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
        if r.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if r.stdout.strip():
            fail(f"{label} source tree modified: "
                 f"{r.stdout.strip().splitlines()[:4]}")
        else:
            print(f"  {label}: clean")
    # AVKON's MMP source set is disjoint; confirm it does not compile notifsrc.
    avkon_build = PORT / "genuine" / "avkon" / "build_avkon.py"
    if avkon_build.exists() and "notifsrc" in avkon_build.read_text():
        print("  note: AVKON references notifsrc; check for duplicated exports")
    else:
        print("  AVKON does not compile notifsrc sources (no duplicate exports)")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="verify existing image")
    a = ap.parse_args()

    if not a.no_build:
        r = run(sys.executable, CHUNK / "build_aknnotify.py")
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_aknnotify_test: build failed")
        sys.stdout.write("".join(
            ln + "\n" for ln in r.stdout.splitlines()
            if ln.startswith("[") and "compile" not in ln))

    result = verify()
    check_provenance()

    print("\n== genuine AKNNOTIFY.DLL ==")
    if result:
        print(f"  exports {result['exports']} ({result['implemented']} genuine, "
              f"{result['trapped']} trapped)  imports {result['imports']} via "
              f"{','.join(result['providers'])}  stubs {result['stubs']}  "
              f"size {result['size']} B")
    else:
        failures.append("image verification did not complete")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: frame, positional exports, PE2 imports and provenance "
          "verified for AKNNOTIFY.DLL")
    return 0


if __name__ == "__main__":
    sys.exit(main())
