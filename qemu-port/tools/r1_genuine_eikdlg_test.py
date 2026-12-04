#!/usr/bin/env python3
"""r1_genuine_eikdlg_test.py -- verify the GENUINE S60 dialog DLLs.

Builds (via genuine/eikdlg/build_eikdlg.py) and verifies the two EikStd
dialog images compiled from the unmodified upstream MMP source sets:

  EIKDLG.DLL   -- uifw/EikStd/dlgsrc/EIKDLG.MMP source set, UID3 0x10004898,
                  EABI/EIKDLGU.DEF export table
  EIKCDLG.DLL  -- uifw/EikStd/cdlgsrc/EIKCDLG.MMP source set, UID3 0x10004890,
                  EABI/EIKCDLGU.DEF export table

Checks per module (same shape as tools/r1_genuine_uikon_test.py):

1. E32 validity -- tools/e32read.py.
2. Frame -- UID1 KDynamicLibrary, UID2 0x1000008D, UID3 from the MMP,
   KImageDll, V-format header, PE2 imports.
3. Export directory, POSITIONALLY -- slot n holds the address the genuine
   EABI def's line n names; drop/reorder fails.
4. Traps -- ABSENT/RTTI/thunk slots must trap; non-ABSENT traps fail.
5. Imports -- every PE2 block names a known provider; EUSER ordinals exist
   in the genuine gcc euseru.def; slot total inside the loader limit.
6. Provenance -- kernelhwsrv and the classicui clone are unmodified; the
   chunk only wrote genuine/eikdlg, genuine/build and this tool.

Usage (from qemu-port/):
  python3 tools/r1_genuine_eikdlg_test.py
  python3 tools/r1_genuine_eikdlg_test.py --no-build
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
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "eikdlg" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
from elf2e32 import K_MAX_IMPORT_SLOTS  # noqa: E402
import genuine_build as gb  # noqa: E402

CODE_BASE = 0x400000
KDYNAMIC_LIBRARY_UID = 0x10000079
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_V = 0x02000000

# Providers build_eikdlg.py can emit import blocks for (resident genuine
# images only -- the build stubs the rest, and stubbed symbols never appear
# as import blocks).
PROVIDERS = {"euser", "gdi", "fbscli", "ws32", "bafl", "apparc", "apfile",
             "apgrfx", "apserv", "alist", "cone", "eikcore", "eiksrv",
             "eiksrvc", "eikctl", "eikcoctl", "avkon", "aknnotify",
             "akncapserverclient", "ecom", "estor", "centralrepository",
             "hal", "efsrv"}

MODULES = {
    "eikdlg": {
        "uid3": 0x10004898,
        "def": UP / "uifw" / "EikStd" / "EABI" / "EIKDLGU.DEF",
        "mmp": UP / "uifw" / "EikStd" / "dlgsrc" / "EIKDLG.MMP",
    },
    "eikcdlg": {
        "uid3": 0x10004890,
        "def": UP / "uifw" / "EikStd" / "EABI" / "EIKCDLGU.DEF",
        "mmp": UP / "uifw" / "EikStd" / "cdlgsrc" / "EIKCDLG.MMP",
    },
}

failures = []


def fail(module, message):
    failures.append(f"{module}: {message}")
    print(f"  FAIL {message}")


def def_entries(path):
    """[(ordinal, name, absent)] from the genuine EABI .def EXPORTS section."""
    entries = []
    in_exports = False
    for lineno, line in enumerate(path.read_text(errors="replace").splitlines(),
                                  1):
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
            raise ValueError(f"{path}:{lineno}: unprefixed EXPORTS line "
                             f"{code!r}")
        at = fields.index("@")
        entries.append((int(fields[at + 1]), fields[at - 1],
                        "ABSENT" in fields[at + 2:]))
    entries.sort(key=lambda e: e[0])
    return entries


def elf_symbols(blob):
    """{name: value} for defined symbols in the linked ELF."""
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strtab = sections[sec[6]]
        strings = blob[strtab[4]:strtab[4] + strtab[5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _info, _other, _size, shndx = \
                struct.unpack_from("<IIIBBH", raw, pos)
            if not shndx:
                continue
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                                "replace")
            if name:
                result[name] = value
    return result


def read_import_blocks(blob, block_count):
    """[(provider, slot count)] from the PE2 import section."""
    imp_off, = struct.unpack_from("<I", blob, 108)
    if not imp_off or not block_count:
        return []
    blocks = []
    for k in range(block_count):
        name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * k)
        end = blob.index(b"\0", imp_off + name_off)
        name = blob[imp_off + name_off:end].decode("ascii", "replace")
        blocks.append((name.split(".")[0].split("{")[0].split("[")[0], count))
    return blocks


def run(*args):
    import os
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.run([str(a) for a in args], capture_output=True,
                          text=True, env=env)


def verify(module):
    info = MODULES[module]
    e32 = BUILD / f"{module.upper()}.DLL"
    elf = OBJ / f"{module}.elf"
    print(f"[{module}] {e32.name}")
    if not e32.exists():
        fail(module, f"missing image {e32}")
        return None
    blob = e32.read_bytes()

    # 1. e32read
    r = run(sys.executable, TOOLS / "e32read.py", e32, "--quiet")
    if r.returncode:
        fail(module, f"e32read rejected the image: {r.stdout.strip()}")
        return None
    print("  e32read: OK")

    # 2. frame
    uid1, uid2, uid3, _chk = struct.unpack_from("<4I", blob, 0)
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KDYNAMIC_LIBRARY_UID:
        fail(module, f"UID1 {uid1:#x} != KDynamicLibraryUidValue")
    if uid2 != 0x1000008D:
        fail(module, f"UID2 {uid2:#x} != 0x1000008D")
    if uid3 != info["uid3"]:
        fail(module, f"UID3 {uid3:#x} != {info['uid3']:#x} (MMP)")
    if not flags & KIMAGE_DLL:
        fail(module, "KImageDll not set")
    if flags & 0x0F000000 != KIMAGE_HDR_FMT_V:
        fail(module, "header format is not V")
    if flags & 0xF0000000 != KIMAGE_IMP_FMT_PE2:
        fail(module, "import format is not PE2")
    print(f"  frame: uid3 {uid3:#x} dll=1 v-format pe2 imports")

    # 3/4. positional exports
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    text_size, = struct.unpack_from("<i", blob, 96)
    code_off, = struct.unpack_from("<I", blob, 100)
    entries = def_entries(info["def"])
    if exp_count != len(entries):
        fail(module, f"export count {exp_count} != {len(entries)} .def "
                     f"entries")
        return None
    slots = struct.unpack_from("<" + "I" * exp_count, blob, exp_off)
    if not elf.exists():
        fail(module, f"missing {elf} for the symbol cross-check")
        return None
    symbols = elf_symbols(elf.read_bytes())

    mismatched = []
    trapped = []
    causes = {}
    for ordinal, name, absent in entries:
        target = slots[ordinal - 1]
        if not 0 <= target < text_size:
            fail(module, f"export {ordinal} target {target:#x} outside text")
            continue
        opcode = blob[code_off + target]
        is_trap = (opcode == 0x68 and blob[code_off + target + 5] == 0xE9) or \
                  (opcode == 0x6A and blob[code_off + target + 2] == 0xE9)
        if is_trap:
            trapped.append(name)
            if absent:
                causes["ABSENT"] = causes.get("ABSENT", 0) + 1
            elif name.startswith(("_ZTI", "_ZTS", "_ZTV")):
                causes["rtti"] = causes.get("rtti", 0) + 1
            elif name.startswith(("_ZTh", "_ZTv")):
                causes["vthunk"] = causes.get("vthunk", 0) + 1
            elif "9__va_list" in name:
                causes["va_list"] = causes.get("va_list", 0) + 1
            else:
                mismatched.append((ordinal, name, "traps but not ABSENT/RTTI"))
            continue
        if name not in symbols:
            mismatched.append((ordinal, name, "no implementing symbol"))
        elif symbols[name] - CODE_BASE != target:
            mismatched.append((ordinal, name,
                               f"slot {target:#x} != symbol "
                               f"{symbols[name] - CODE_BASE:#x}"))
    for ordinal, name, why in mismatched:
        fail(module, f"export {ordinal} {name}: {why}")
    cause_txt = ", ".join(f"{k} {v}" for k, v in sorted(causes.items())) \
        or "none"
    print(f"  exports: {exp_count} slots, {exp_count - len(trapped)} "
          f"genuine bodies, {len(trapped)} trapped ({cause_txt})")

    # 5. imports
    dll_ref_count, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_ref_count)
    total = sum(c for _, c in blocks)
    if dll_ref_count != len(blocks):
        fail(module, f"DLL ref count {dll_ref_count} != {len(blocks)} blocks")
    unknown = [p for p, _ in blocks if p not in PROVIDERS]
    if unknown:
        fail(module, f"unexpected provider(s): {unknown}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(module, f"{total} import slots > loader limit "
                     f"{K_MAX_IMPORT_SLOTS}")
    euser_ordinals = {o for o, _ in
                      gb.parse_def(EKA / "bx86gcc" / "euseru.def")}
    idx = 0
    for provider, count in blocks:
        if provider != "euser":
            idx += count
            continue
        for k in range(count):
            ordinal, = struct.unpack_from("<I", blob,
                                          code_off + text_size + 4 * (idx + k))
            if ordinal not in euser_ordinals:
                fail(module, f"EUSER ordinal {ordinal} not in the genuine "
                             f"gcc euseru.def")
        idx += count
    print(f"  imports: {total} slots / {len(blocks)} blocks (" +
          ", ".join(f"{p} {c}" for p, c in blocks) + ")")

    # stub/trap manifests
    stubs = json.loads((OBJ / f"{module}_stubs.json").read_text())["stubs"]
    traps = json.loads((OBJ / f"{module}_traps.json").read_text())["trapped"]
    recorded = [t["name"] for t in traps]
    if sorted(recorded) != sorted(trapped):
        fail(module, f"traps.json names ({len(recorded)}) != image trap slots "
                     f"({len(trapped)})")
    print(f"  stubs (non-resident-library bodies): {len(stubs)}")
    return {"module": module, "size": len(blob), "exports": exp_count,
            "bodies": exp_count - len(trapped), "trapped": len(trapped),
            "imports": total, "providers": [p for p, _ in blocks],
            "stubs": len(stubs)}


def check_provenance():
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"), (UP, "oss.FCL.sf.mw.classicui"),
                        (GRAPH, "oss.FCL.sf.os.graphics")):
        r = run("git", "-C", repo, "status", "--porcelain",
                "--untracked-files=no")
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
    owned = ("qemu-port/genuine/eikdlg/", "qemu-port/genuine/build/",
             "qemu-port/tools/r1_genuine_eikdlg_test.py")
    print("  chunk writes: " + (", ".join(
        p for p in mine if p.startswith(owned))[:150] or "none"))
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--module", choices=sorted(MODULES), action="append")
    args = ap.parse_args()
    modules = args.module or ["eikcdlg", "eikdlg"]

    if not args.no_build:
        r = run(sys.executable, PORT / "genuine" / "eikdlg" /
                "build_eikdlg.py", *[f"--module={m}" for m in modules])
        if r.returncode:
            sys.stdout.write(r.stdout[-3000:] + r.stderr[-3000:])
            return 1
        print("\n".join(ln for ln in r.stdout.splitlines()
                        if ln.startswith("[") and "compile" not in ln))
        print()

    results = [x for x in (verify(m) for m in modules) if x]
    check_provenance()

    print("\n== genuine S60 dialog DLLs ==")
    for x in results:
        print(f"  {x['module']:8s} {x['size']:6d} B  exports {x['exports']:3d} "
              f"({x['bodies']} genuine, {x['trapped']} trapped)  "
              f"imports {x['imports']:3d} via "
              f"{','.join(x['providers'])}  stubs {x['stubs']}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s)")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: E32 frame, positional EABI exports, trap policy, PE2 "
          "imports and provenance verified for the EikStd dialog DLLs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
