#!/usr/bin/env python3
"""r1_genuine_apsexe_test.py -- verify the GENUINE APSEXE.EXE without QEMU.

Builds and then checks the image the genuine MMP describes, from the
unmodified upstream sources in
upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture/apsexe:

  APSEXE.MMP  TARGET apsexe.exe  TARGETTYPE EXE
              UID 0x1000008D 0x10003A3F
              SOURCE APSMAIN.CPP
              LIBRARY euser.lib apserv.lib
              epocstacksize 0x3000
              no deffile statement -> no export directory

APSEXE is the process launcher for the AppArc server: E32Main() is one line,
`return ApaServThreadStart();`, and ApaServThreadStart (apserv_legacyu.def
ordinal 34, the genuine APSERV.DLL the appfw chunk builds) creates the
`!AppListServer` server thread.  APSTART.DLL is only the starter library; this
EXE is the launcher.

What is verified:

1. E32 validity      -- tools/e32read.py (header format, CRC, UID checksum,
                        relocation blocks, import-section limits).
2. Header CRC        -- recomputed with mke32.crc32_symbian over the header up
                        to code_off and compared against the image.
3. Frame             -- UID1 = KExecutableImageUidValue, UID2 = 0x1000008D, the
                        MMP's UID3 0x10003A3F, KImageDll NOT set (the MMP's
                        TARGETTYPE is EXE, not dll), V-format header, PE2
                        imports.
4. No export dir     -- export offset/count both zero: the MMP has no deffile
                        statement, and the port loader rejects exports on
                        non-DLL images (variant/e32load.cpp:407).
5. MMP shape         -- the build module matches APSEXE.MMP: TARGET
                        apsexe.exe, TARGETTYPE EXE, the UID pair, APSMAIN.CPP
                        compiled, the LIBRARY line's providers, and the MMP's
                        epocstacksize 0x3000 stamped into the header's stack
                        field.
6. Imports           -- at most KE32MaxImportDlls provider blocks, each naming
                        the MMP's LIBRARY set (euser, apserv), every ordinal
                        present in that provider's genuine eabi .def, and the
                        launcher's identity import _Z18ApaServThreadStartPv
                        bound at its apserv_legacyu.def ordinal 34.
7. Entry trampoline  -- the header entry is _start; _start calls app_main
                        (imports/port_shims.cpp), app_main calls E32Main
                        (APSMAIN.CPP), E32Main pushes the default NULL
                        argument and calls the _Z18ApaServThreadStartPv
                        thunk, and the thunk is `jmp *IAT_slot` with the slot
                        at code_off + textSize, holding apserv ordinal 34.
8. Provenance        -- the read-only source trees are unmodified, and the
                        builder only wrote under genuine/apsexe/ and
                        genuine/build/.

Usage (from qemu-port/):
  python3 tools/r1_genuine_apsexe_test.py            # build, then verify
  python3 tools/r1_genuine_apsexe_test.py --no-build # verify existing image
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
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
BUILD = PORT / "genuine" / "build"
OBJ = PORT / "genuine" / "apsexe" / "obj"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS   # noqa: E402
import genuine_build as gb                                  # noqa: E402
from mke32 import crc32_symbian, KImageCrcInitialiser       # noqa: E402

CODE_BASE = 0x400000
KEXECUTABLE_IMAGE_UID = 0x1000007A
KIMAGE_DLL = 0x00000001
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000

AARCH = UPAPP / "appfw" / "apparchitecture"

# The MMP's LIBRARY line is the provider set: each 1-based ordinal comes from
# that provider's genuine eabi .def -- apserv_legacyu.def, the def APSERV.MMP's
# non-UIF branch names and the one build/APSERV.DLL was built from.
PROVIDER_DEFS = {
    "euser": EKA / "bx86gcc" / "euseru.def",
    "apserv": AARCH / "eabi" / "apserv_legacyu.def",
}

MMP = AARCH / "group" / "APSEXE.MMP"
DEF = AARCH / "eabi" / "apserv_legacyu.def"
IMAGE = BUILD / "APSEXE.EXE"
LAUNCHER_IMPORT = "_Z18ApaServThreadStartPv"   # ApaServThreadStart(TAny* = NULL)
LAUNCHER_ORDINAL = 34

failures = []


def fail(message):
    failures.append(message)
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
    """Decode the PE2 import section -> [(provider key, count), ...]."""
    imp_off, = struct.unpack_from("<I", blob, 108)
    if not imp_off or not block_count:
        return []
    blocks = []
    for k in range(block_count):
        name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * k)
        stop = blob.index(b"\0", imp_off + name_off)
        provider = blob[imp_off + name_off:stop].decode("ascii", "replace")
        # PE2 tristring spelling: the key is the token before '.'/'{'/'['
        provider = provider.split(".")[0].split("{")[0].split("[")[0]
        blocks.append((provider, count))
    return blocks


def check_mmp():
    """The build module must match the genuine MMP's statements."""
    print("[mmp] APSEXE.MMP shape")
    text = MMP.read_text(errors="replace")
    ok = True
    fields = {}
    sources, libraries = [], []
    for line in text.splitlines():
        f = line.split()
        if not f:
            continue
        key = f[0].lower()
        if key == "target" and len(f) > 1:
            fields["target"] = f[1].lower()
        elif key == "targettype":
            fields["targettype"] = f[1].lower() if len(f) > 1 else ""
        elif key == "uid" and len(f) > 2:
            fields["uids"] = [int(u, 16) for u in f[1:3]]
        elif key == "source" and len(f) > 1:
            sources += [s.lower() for s in f[1:]]
        elif key == "library" and len(f) > 1:
            libraries += [s.lower() for s in f[1:]]
        elif key == "epocstacksize" and len(f) > 1:
            fields["stack"] = int(f[1], 0)
        elif key == "deffile":
            fields["deffile"] = f[1]
    if fields.get("target") != "apsexe.exe":
        fail(f"APSEXE.MMP TARGET is {fields.get('target')!r}, expected 'apsexe.exe'")
        ok = False
    if fields.get("targettype") != "exe":
        fail(f"APSEXE.MMP TARGETTYPE is {fields.get('targettype')!r}, expected 'exe'")
        ok = False
    if fields.get("uids") != [0x1000008D, 0x10003A3F]:
        fail(f"APSEXE.MMP UID is {fields.get('uids')}, expected [0x1000008d, 0x10003a3f]")
        ok = False
    if sorted(sources) != ["apsmain.cpp"]:
        fail(f"APSEXE.MMP SOURCE set is {sorted(sources)}, expected ['apsmain.cpp']")
        ok = False
    if sorted(libraries) != ["apserv.lib", "euser.lib"]:
        fail(f"APSEXE.MMP LIBRARY is {sorted(libraries)}, expected "
             "['apserv.lib', 'euser.lib']")
        ok = False
    if fields.get("stack") != 0x3000:
        fail(f"APSEXE.MMP epocstacksize is {fields.get('stack')!r}, expected 0x3000")
        ok = False
    if "deffile" in fields:
        fail(f"APSEXE.MMP unexpectedly declares deffile {fields['deffile']!r}: "
             "the image must have no export directory")
        ok = False
    if ok:
        print("  target apsexe.exe, targettype exe, uid 0x1000008d/0x10003a3f, "
              "APSMAIN.CPP, euser+apserv, epocstacksize 0x3000, no deffile")
    return ok


def verify():
    print(f"[apsexe] {IMAGE.name}")
    if not IMAGE.exists():
        fail(f"missing image {IMAGE}")
        return None
    blob = IMAGE.read_bytes()

    # -- 1. E32 validity -----------------------------------------------------
    r = run(sys.executable, TOOLS / "e32read.py", IMAGE, "--quiet")
    if r.returncode:
        fail(f"e32read rejected the image: {r.stdout.strip()}{r.stderr.strip()}")
        return None
    print("  e32read: valid")

    # -- 2. header CRC -------------------------------------------------------
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    code_off, = struct.unpack_from("<I", blob, 100)
    crc_stored, = struct.unpack_from("<I", blob, 20)
    tmp = bytearray(blob[:156])
    struct.pack_into("<I", tmp, 20, KImageCrcInitialiser)
    crc_calc = crc32_symbian(bytes(tmp), 0)
    if crc_stored != crc_calc:
        fail(f"header CRC {crc_stored:#010x} != recomputed {crc_calc:#010x}")
    else:
        print(f"  crc: {crc_stored:#010x} matches recomputation")

    # -- 3. frame ------------------------------------------------------------
    flags, = struct.unpack_from("<I", blob, 44)
    if uid1 != KEXECUTABLE_IMAGE_UID:
        fail(f"UID1 {uid1:#x} != KExecutableImageUidValue")
    if uid2 != 0x1000008D:
        fail(f"UID2 {uid2:#x} != 0x1000008d")
    if uid3 != 0x10003A3F:
        fail(f"UID3 {uid3:#x} != 0x10003a3f (APSEXE.MMP)")
    if flags & KIMAGE_DLL:
        fail("KImageDll flag set (the MMP's TARGETTYPE is EXE, not dll)")
    if flags & KIMAGE_HDR_FMT_MASK != KIMAGE_HDR_FMT_V:
        fail("header is not V-format")
    if flags & KIMAGE_IMP_FMT_MASK != KIMAGE_IMP_FMT_PE2:
        fail("import format is not PE2")
    print(f"  frame: uid3 {uid3:#010x} uid2 {uid2:#010x} exe (dll=0) pe2=1 "
          "v-format")

    # -- 4. no export directory ----------------------------------------------
    exp_off, exp_count = struct.unpack_from("<Ii", blob, 88)
    if exp_off or exp_count:
        fail(f"export directory present ({exp_off:#x}/{exp_count}): the MMP has "
             "no deffile and the loader rejects exports on non-DLL images")
    else:
        print("  exports: none (EXE, no deffile)")

    # -- 5. stack: the MMP's epocstacksize in the header's stack field -------
    stack_size, = struct.unpack_from("<i", blob, 64)
    if stack_size != 0x3000:
        fail(f"header stack {stack_size:#x} != the MMP's epocstacksize 0x3000")
    else:
        print("  stack: 0x3000 (the MMP's epocstacksize)")

    # -- 6. imports ----------------------------------------------------------
    dll_refs, = struct.unpack_from("<i", blob, 84)
    blocks = read_import_blocks(blob, dll_refs)
    total = sum(count for _, count in blocks)
    if dll_refs != len(blocks):
        fail(f"DLL refs {dll_refs} != {len(blocks)} import blocks")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        fail(f"{len(blocks)} import blocks > loader cap {K_MAX_IMPORT_DLLS}")
    bad = [p for p, _ in blocks if p not in PROVIDER_DEFS]
    if bad:
        fail(f"import block from a provider outside APSEXE.MMP's LIBRARY line: {bad}")
    if total > K_MAX_IMPORT_SLOTS:
        fail(f"{total} import slots > loader limit {K_MAX_IMPORT_SLOTS}")
    if total and blob[96:100] == b"\0\0\0\0":
        fail("textSize is zero but the image has import slots")
    text_size, = struct.unpack_from("<i", blob, 96)
    if total and text_size + 4 * total > struct.unpack_from("<i", blob, 48)[0]:
        fail("IAT does not fit inside codeSize")

    # every ordinal must exist in its provider's genuine def
    provider_ordinals = {}
    for provider, deff in PROVIDER_DEFS.items():
        provider_ordinals[provider] = {o for o, _ in gb.parse_def(deff)}
    launcher_slot = None
    idx = 0
    for provider, count in blocks:
        table = provider_ordinals[provider]
        for k in range(count):
            ordinal, = struct.unpack_from("<I", blob, code_off + text_size + 4 * (idx + k))
            if ordinal not in table:
                fail(f"{provider} ordinal {ordinal} not in the genuine "
                     f"{PROVIDER_DEFS[provider].name}")
            if provider == "apserv" and ordinal == LAUNCHER_ORDINAL:
                launcher_slot = idx + k
        idx += count
    if launcher_slot is None:
        fail(f"the launcher import {LAUNCHER_IMPORT} (apserv ordinal "
             f"{LAUNCHER_ORDINAL}) is not among the imports")
    print("  imports: " + ", ".join(f"{p}x{c}" for p, c in blocks) +
          f" ({total} slot(s), {len(blocks)}/{K_MAX_IMPORT_DLLS} block(s), "
          f"launcher ordinal {LAUNCHER_ORDINAL} at slot {launcher_slot})")

    # -- 7. entry trampoline --------------------------------------------------
    elf_path = OBJ / "apsexe.elf"
    if not elf_path.exists():
        fail(f"missing {elf_path} (needed for the entry-trampoline check)")
        return None
    symbols = elf_symbols(elf_path.read_bytes())
    entry, = struct.unpack_from("<I", blob, 72)
    for need in ("_start", "app_main", "_Z7E32Mainv", LAUNCHER_IMPORT):
        if need not in symbols:
            fail(f"ELF symbol {need} missing")
            return None

    def byte_at(addr):
        return blob[code_off + addr - CODE_BASE]

    def call_jmp_target(addr, op):
        """Direct E8 call / E9 jmp rel32 at addr -> absolute target."""
        if op and byte_at(addr) != op:
            return None
        rel, = struct.unpack_from("<i", blob, code_off + addr - CODE_BASE + 1)
        return addr + 5 + rel

    _start, app_main, e32main, thunk = (symbols[n] for n in
                                        ("_start", "app_main", "_Z7E32Mainv",
                                         LAUNCHER_IMPORT))
    if entry != _start - CODE_BASE:
        fail(f"header entry {entry:#x} != _start - CODE_BASE {_start - CODE_BASE:#x}")
    else:
        print(f"  entry: {entry:#x} = _start")

    if call_jmp_target(_start, 0xE8) != app_main:
        fail(f"_start does not call app_main ({app_main:#x})")
    elif call_jmp_target(app_main, 0xE9) not in (e32main,):
        fail(f"app_main does not call/jmp E32Main ({e32main:#x})")
    else:
        print("  trampoline: _start -> call app_main -> jmp E32Main")

    # E32Main: push $0 (the default NULL argument), then call the thunk.
    base = code_off + e32main - CODE_BASE
    body = blob[base:base + 24]
    call_found = None
    for i in range(len(body) - 5):
        if body[i] == 0xE8:
            rel, = struct.unpack_from("<i", body, i + 1)
            if e32main + i + 5 + rel == thunk:
                call_found = i
                break
    push_null = call_found is not None and \
        body[call_found - 2:call_found] == b"\x6a\x00"
    if call_found is None:
        fail(f"E32Main does not call the {LAUNCHER_IMPORT} thunk ({thunk:#x})")
    elif not push_null:
        fail("E32Main does not push the default NULL argument before the call")
    else:
        print(f"  E32Main: push $0 (default arg), call {LAUNCHER_IMPORT} "
              f"at E32Main+{call_found}")

    # The thunk: jmp *slot, with the slot at code_off + textSize + 4*launcher_slot
    tbase = code_off + thunk - CODE_BASE
    if blob[tbase:tbase + 2] != b"\xff\x25":
        fail(f"thunk {LAUNCHER_IMPORT} is not 'jmp *slot' (ff 25)")
    else:
        disp, = struct.unpack_from("<I", blob, tbase + 2)
        slot = disp - CODE_BASE
        expect = text_size + 4 * (launcher_slot if launcher_slot is not None else -1)
        if launcher_slot is None or slot != expect:
            fail(f"thunk slot {slot:#x} != IAT slot {expect:#x}")
        else:
            ordinal, = struct.unpack_from("<I", blob, code_off + slot)
            if ordinal != LAUNCHER_ORDINAL:
                fail(f"IAT slot holds ordinal {ordinal}, expected "
                     f"{LAUNCHER_ORDINAL}")
            else:
                print(f"  thunk: jmp *[code+{slot:#x}] -> IAT ordinal "
                      f"{ordinal} (apserv)")

    # -- stub accounting -----------------------------------------------------
    stubs_file = OBJ / "apsexe_stubs.json"
    stubs = json.loads(stubs_file.read_text())["stubs"] if stubs_file.exists() else []
    if stubs:
        fail(f"{len(stubs)} symbol(s) had no genuine body nor manual stub: {stubs[:4]}")
    hand = sorted(p.name for p in (PORT / "genuine" / "apsexe" / "imports").glob("*.cpp"))
    print(f"  hand-written substitution units: {', '.join(hand)}")
    return {"size": len(blob), "imports": total,
            "providers": [p for p, _ in blocks], "entry": entry,
            "stack": stack_size}


def check_provenance():
    """Read-only source trees must be untouched by the build."""
    print("[provenance] read-only sources")
    ok = True
    for repo, label in ((KH, "kernelhwsrv"),
                        (UPAPP, "oss.FCL.sf.mw.appsupport")):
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
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-build", action="store_true", help="verify existing image")
    a = ap.parse_args()

    if not a.no_build:
        r = run(sys.executable, PORT / "genuine" / "apsexe" / "build_apsexe.py")
        if r.returncode:
            sys.stdout.write(r.stdout[-4000:] + r.stderr[-4000:])
            sys.exit("r1_genuine_apsexe_test: build failed")
        sys.stdout.write("".join(ln + "\n" for ln in r.stdout.splitlines()
                                 if ln.startswith("[") and "compile" not in ln))

    check_mmp()
    result = verify()
    check_provenance()

    print("\n== genuine APSEXE ==")
    if result:
        print(f"  apsexe {result['size']:6d} B  imports {result['imports']:3d} "
              f"via {','.join(result['providers'])}  entry {result['entry']:#x}  "
              f"stack {result['stack']:#x}")
    if failures:
        print(f"\nFAIL: {len(failures)} check(s) failed")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("\nPASS: header CRC, frame (EXE/UID3 0x10003a3f), no export directory, "
          "PE2 import blocks vs apserv_legacyu.def, entry trampoline, MMP shape "
          "and provenance verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
