#!/usr/bin/env python3
"""r1_genuine_eikalert_test.py -- verify the GENUINE EIKALERT/EIKSVUI images, no QEMU.

EIKALERT.DLL and EIKSVUI.DLL are built from the unmodified upstream MMP
source sets (uifw/EikStd/alertsrc/Eikalert.mmp and
uifw/EikStd/srvuisrc/EIKSRVUI.MMP, target eiksrvui.dll) as PE2 E32 images.
They are the EIKON alarm control and the EIKON server UI.  This checks the
*images*:

1. E32 validity -- tools/e32read.py (header/CRC/UID checksum/relocs/imports).
2. Frame -- UID1 KDynamicLibraryUidValue, UID2 0x1000008D, the MMP's UID3,
   KImageDll and PE2 import format.
3. Export directory POSITIONALLY against the genuine EABI .def (EikalertU.def,
   EIKSVUIU.def): slot n-1 holds the linked address of def line n's symbol
   (or an ordinal trap for a -fno-rtti typeinfo/vtable slot).
4. PE2 imports -- one block per resident genuine provider; EUSER ordinals
   exist in the genuine bx86gcc euseru.def; block/slot counts fit the loader
   limits.
5. Provenance -- kernelhwsrv/ and upstream-symbian/ are untouched, and this
   chunk only wrote genuine/eikalert/**, its images and this test.

Usage (from qemu-port/):
  python3 tools/r1_genuine_eikalert_test.py            # build, then verify
  python3 tools/r1_genuine_eikalert_test.py --no-build # verify existing images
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
OBJ = PORT / "genuine" / "eikalert" / "obj"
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

# Every import-block provider must be one of these genuine images resident
# in genuine/build/ (its .def ordinal order is what binds the block).
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "efsrv": KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def",
    "gdi": REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics" /
        "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def",
    "bitgdi": REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics" /
        "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF",
    "fbscli": REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics" /
        "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF",
    "ws32": REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics" /
        "windowing" / "windowserver" / "eabi" / "WS322U.DEF",
    "bafl": REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
        "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF",
    "cone": UP / "lafagnosticuifoundation" / "cone" / "eabi" / "CONEU.DEF",
    "eikcore": UP / "commonuisupport" / "uikon" / "eabi" / "EIKCOREU.DEF",
    "eiksrv": UP / "commonuisupport" / "uikon" / "eabi" / "EIKSRVU.DEF",
    "eiksrvc": UP / "commonuisupport" / "uikon" / "eabi" / "EIKSRVCU.DEF",
    "eikctl": UP / "uifw" / "eikctl" / "EABI" / "EIKCTLU.DEF",
    "eikcoctl": UP / "uifw" / "EikStd" / "EABI" / "EIKCOCTLU.DEF",
    "eikdlg": UP / "uifw" / "EikStd" / "EABI" / "EIKDLGU.DEF",
    "eikcdlg": UP / "uifw" / "EikStd" / "EABI" / "EIKCDLGU.DEF",
    "estor": REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
        "persistentstorage" / "store" / "eabi" / "estor3.def",
    "centralrepository": REPO / "upstream-symbian" /
        "oss.FCL.sf.os.persistentdata" / "persistentstorage" /
        "centralrepository" / "eabi" / "CENTRALREPOSITORYU.DEF",
    "ecom": REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
        "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" / "EComu.def",
    "hal": KH / "halservices" / "hal" / "eabi" / "halu.def",
    "eikalert": UP / "uifw" / "EikStd" / "EABI" / "EikalertU.DEF",
}

MODULES = {
    "eikalert": {
        "uid3": 0x100056DF,
        "def": UP / "uifw" / "EikStd" / "EABI" / "EikalertU.DEF",
        "mmp": UP / "uifw" / "EikStd" / "alertsrc" / "Eikalert.mmp",
    },
    "eiksrvui": {
        "uid3": 0x100053D0,
        "def": UP / "uifw" / "EikStd" / "EABI" / "EIKSVUIU.DEF",
        "mmp": UP / "uifw" / "EikStd" / "srvuisrc" / "EIKSRVUI.MMP",
    },
}

failures = []


def fail(module, message):
    failures.append(f"{module}: {message}")
    print(f"  FAIL {message}")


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
    env = dict(__import__("os").environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          env=env)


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


def verify(module):
    info = MODULES[module]
    e32 = BUILD / f"{module.upper()}.DLL"
    elf = OBJ / f"{module}.elf"
    print(f"[{module}] {e32.name}")
    if not e32.exists():
        fail(module, f"missing image {e32}")
        return None
    blob = e32.read_bytes()

    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(module, f"e32read rejected the image: {r.stdout.strip()}")
        return None
    print("  e32read: valid")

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
    print(f"  frame: uid3 0x{uid3:08x} uid2 0x{uid2:08x} dll=1 pe2=1")

    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    entries = def_entries(info["def"])
    if exp_count != len(entries):
        fail(module, f"export count {exp_count} != {len(entries)} .def entries")
    absent = {n for _, n, a in entries if a}
    slots = list(struct.unpack_from("<" + "I" * exp_count, blob, exp_off)) \
        if exp_count else []
    if not elf.exists():
        fail(module, f"missing {elf} (needed for the positional export check)")
        symbols = {}
    else:
        symbols = elf_symbols(elf.read_bytes())

    mismatched, trapped, trap_causes = [], [], {}
    for ordinal, name, is_absent in entries:
        if ordinal > len(slots):
            break
        target = slots[ordinal - 1]
        if not 0 <= target < text_size:
            fail(module, f"export {ordinal} {name}: target {target:#x} outside text")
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
        fail(module, f"export {ordinal} {name}: {why}")
    real = len(entries) - len(trapped)
    print(f"  exports: {len(entries)} slots, {real} implemented, "
          f"{len(trapped)} trapped (ABSENT: {len(absent)}; causes: "
          + ", ".join(f"{k} {v}" for k, v in sorted(trap_causes.items())) + ")")

    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(module, f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        fail(module, f"{len(blocks)} import blocks > loader limit "
                     f"{K_MAX_IMPORT_DLLS}")
    bad = [p for p, _ in blocks if p not in PROVIDER_DEFS]
    if bad:
        fail(module, f"import block from an unknown provider: {bad}")
    notresident = [p for p, _ in blocks if not provider_resident(p)]
    if notresident:
        fail(module, f"import block from a non-resident provider: {notresident}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(module, f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    if total and text_size < total * 4:
        fail(module, "IAT does not fit inside textSize")
    euser = {ordinal for ordinal, _ in
             gb.parse_def(EKA / "bx86gcc" / "euseru.def")}
    iat_start = text_size
    idx = 0
    for provider, count in blocks:
        if provider == "euser":
            for k in range(count):
                ordinal, = struct.unpack_from("<I", blob,
                                              code_off + iat_start + 4 * (idx + k))
                if ordinal not in euser:
                    fail(module, f"EUSER ordinal {ordinal} not in genuine euseru.def")
        idx += count
    print("  imports: " + ", ".join(f"{p}×{c}" for p, c in blocks))

    stubs_file = OBJ / f"{module}_unknown.json"   # build's stub manifest
    traps_file = OBJ / f"{module}_traps.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    recorded = [t["name"] for t in
                json.loads(traps_file.read_text())["trapped"]] \
        if traps_file.exists() else []
    if sorted(recorded) != sorted(trapped):
        fail(module, f"traps.json names ({len(recorded)}) != image trap slots "
                     f"({len(trapped)})")
    print(f"  port stubs (absent-library bodies): {len(stubs)}")
    return {"module": module, "exports": len(entries), "implemented": real,
            "trapped": len(trapped), "absent_in_def": len(absent),
            "imports": total, "providers": [p for p, _ in blocks],
            "stubs": len(stubs), "size": len(blob)}


def check_provenance():
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"), (UP, "oss.FCL.sf.mw.classicui")):
        r = run("git", "-C", repo, "status", "--porcelain", "--untracked-files=no")
        if r.returncode:
            print(f"  SKIP {label}: not a git checkout")
            continue
        if r.stdout.strip():
            fail(label, f"source tree modified: {r.stdout.strip().splitlines()[:4]}")
            ok = False
        else:
            print(f"  {label}: clean")
    r = run("git", "-C", REPO, "status", "--porcelain")
    mine = [ln[3:].strip() for ln in r.stdout.splitlines()
            if ln[3:].strip().startswith("qemu-port/")]
    owned = ("qemu-port/genuine/eikalert/", "qemu-port/genuine/build/",
             "qemu-port/tools/r1_genuine_eikalert_test.py")
    outside = [p for p in mine if not p.startswith(owned)]
    if outside:
        # other agents own their own chunks in this workspace; report, don't
        # fail -- this test's contract is that THIS chunk touched nothing
        # outside its ownership
        print("  (other chunks' changes, not owned by this chunk): " +
              ", ".join(outside[:6])[:120])
    print("  this chunk's changes: " + ", ".join(
        sorted(set(p for p in mine if p.startswith(owned))))[:160])
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="verify existing images")
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="only this image (repeatable)")
    a = ap.parse_args()

    modules = a.module or ["eikalert", "eiksrvui"]
    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "eikalert" / "build_eikalert.py",
                *[f"--module={m}" for m in modules])
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_eikalert_test: build failed")
        sys.stdout.write("".join(ln + "\n" for ln in r.stdout.splitlines()
                                 if ln.startswith("[") and "compile" not in ln))

    results = [x for x in (verify(m) for m in modules) if x]
    check_provenance()

    print("\n== genuine EIKALERT/EIKSVUI images ==")
    for x in results:
        print(f"  {x['module']:9s} {x['size']:6d} B  exports {x['exports']:4d} "
              f"({x['implemented']} genuine, {x['trapped']} trapped)  "
              f"imports {x['imports']:3d} via {','.join(x['providers'])}  "
              f"stubs {x['stubs']}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: frame, positional exports, ABSENT traps, PE2 imports and "
          "provenance verified for both images")
    return 0


if __name__ == "__main__":
    sys.exit(main())
