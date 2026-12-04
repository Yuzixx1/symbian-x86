#!/usr/bin/env python3
"""build_apstart.py -- build the GENUINE APSTART image as a PE2 E32 DLL.

Source is the unmodified upstream file set named by the real MMP in
upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture (read-only):

  group/APSTART.MMP == apstart/apstart.mmp
      TARGET   apstart.dll
      TARGETTYPE dll
      UID      0x1000008D 0x200086A0
      SOURCEPATH ../apstart
      SOURCE   apstart.cpp apststd.cpp
      LIBRARY  euser.lib apparc.lib apgrfx.lib
      deffile (none stated; the shipped binary's export list is the genuine
               eabi/apstartu.def -- one NONAME export, ordinal 1,
               _ZN12CApaAppStart4NewLEv, already Itanium-mangled)

APSTART is the CApaAppStart starter implementation (derivee of CApaStarter):
it opens an RApaLsSession to the `!AppListServer` server, waits for the app
list's initial population, and starts applications through
RApaLsSession::StartApp.  It is built with the MMP's targettype, DLL, because
the export directory is what SYSAGT/SysStart bind apstart.lib ordinals
against -- the port loader rejects exports on non-DLL images
(variant/e32load.cpp:407).  Note the MMP names a DLL: the EXE that launches
the !AppListServer process in the genuine tree is apsexe.exe (APSEXE.MMP,
apsexe/APSMAIN.CPP, E32Main -> ApaServThreadStart), a different component and
not this chunk's brief.

Providers follow the MMP's LIBRARY line: EUSER (U::*, RTimer, RBuf16,
CleanupStack, CBase::Extension_, RHandleBase::Close), APPARC
(CApaCommandLine::NewLC/SetCommandL/SetTailEndL/SetExecutableNameL) and APGRFX
(RApaLsSession ctor/Connect/StartApp/Register/CancelListPopulation...).  Each
provider's 1-based ordinal comes from its genuine eabi .def, the same ones
genuine/aplist and genuine/appfw bind against.

Conventions (compile flags, define set, include roots, link scripts, parse_def,
CODE_BASE) are imported from tools/genuine_build.py; PE2 packing with N
provider import blocks is genuine/pack_multi.py; the two-pass link producing an
image with BOTH many PE2 imports and a genuine export directory is the one
genuine/aplist/build_aplist.py uses.

Port glue (this chunk's only non-upstream code, all under genuine/apstart/):
  imports/inc/apastarter.h -- the SDK-era CApaStarter base header is not in
  the upstream tree; the substitute declares the base exactly as apstart.h
  overrides it (CBase-derived, so no CApaStarter symbol is imported).
  imports/port_shims.cpp -- arena operator delete (the port's EUSER exports
  none) and E32MissingExportTrap for the trap policy.  APSTART's genuine def
  has one fully-implemented export, so no trap slot is expected.

Usage (from qemu-port/):
  python3 genuine/apstart/build_apstart.py                # build + e32read
  python3 genuine/apstart/build_apstart.py --compile-only # compile + report only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/apstart
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UPAPP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (compile flags/defines/link scripts)
import pack_multi                     # noqa: E402  (PE2 packer, N provider blocks)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (variant/qemu_variant.h limit)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

AARCH = UPAPP / "appfw" / "apparchitecture"
APSTART_SRC = AARCH / "apstart"
APPUTILS = UPOS / "lowlevellibsandfws" / "apputils" / "inc"
APMIME_INC = UPOS / "genericservices" / "mimerecognitionfw" / "inc"
FSERV = KH / "userlibandfileserver" / "fileserver" / "inc"

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree ---------------------------------------------------
# Same generated epoc32/include-style symlink tree as genuine/aplist/build_aplist.py.
# APSTART's header chain needs: <apacmdln.h>/<apgcli.h>/apadef/apaid (AARCH/inc),
# <badesca.h> (ossrv apputils), <f32file.h> (fileserver), <s32strm.h> (the
# genuine stream store's INC) and the substitute <apastarter.h> (imports/inc).
CASEFOLD_DIRS = {
    "": [
        AARCH / "inc", AARCH / "traces",
        APSTART_SRC,
        APPUTILS,
        APMIME_INC,          # apmstd.h / apmrec.h (apgcli.h chain)
        FSERV,
        REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
        / "persistentstorage" / "store" / "INC",
        EKA / "include",
        IMPORTS / "inc",
    ],
}

MODULE = {
    "name": "apstart",
    # apstart.mmp: TARGET apstart.dll, TARGETTYPE dll, UID 0x1000008D
    # 0x200086A0, SOURCEPATH ../apstart, no deffile statement -- the shipped
    # binary's export list is eabi/apstartu.def (one NONAME export).
    "uid2": 0x1000008D, "uid3": 0x200086A0,
    "def": AARCH / "eabi" / "apstartu.def",
    "mmp": APSTART_SRC / "apstart.mmp",
    "srcpath": APSTART_SRC,
    "sources": ["apstart.cpp", "apststd.cpp"],
    "incs": [AARCH / "inc", APSTART_SRC, APPUTILS],
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider images, in import-block resolution order -- exactly the MMP's
# LIBRARY line (euser.lib apparc.lib apgrfx.lib), each with its genuine eabi
# .def as the ordinal source.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("apparc", AARCH / "eabi" / "APPARCU.DEF"),
    ("apgrfx", AARCH / "eabi" / "apgrfx_legacyu.def"),
]

# Genuine export slots with no implementing symbol in this tree.  Same policy
# as genuine/aplist: typeinfo/vtable objects a -fno-rtti build cannot emit
# legitimately trap with their ordinal.  APSTART's single def export is a real
# function, so this list is expected to match nothing here.
NO_SOURCE_TRAP_PREFIXES = ("_ZTI", "_ZTS", "_ZTV")


def run(*args, **kw):
    # The harness exports an LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus.  Strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout + r.stderr)
    return r


def build_include_tree():
    """Recreate the epoc32/include layout as a case-folded symlink tree."""
    for sub, dirs in CASEFOLD_DIRS.items():
        target_dir = INC_GEN / sub
        target_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if not srcdir.is_dir():
                raise SystemExit(f"missing include source dir: {srcdir}")
            files += sorted((f for f in srcdir.iterdir() if f.is_file()),
                            key=lambda p: (p.name, str(p)))
        # Exact spellings claim their own name first, then case-folded aliases
        # fill in what is left, so a file never wins a folded name by readdir
        # order over the real header that carries it.
        for f in files:
            link = target_dir / f.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(f.resolve())
        for f in files:
            for alias in (f.name.lower(), f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix,
                          f.stem.upper() + f.suffix.upper()):
                link = target_dir / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())


def includes_for(mod):
    return list(mod["incs"]) + [INC_GEN, IMPORTS / "inc"] + \
        list(gb.GENUINE_INCLUDES)


def compile_one(src, obj, incs, defines):
    cmd = ["g++"] + list(gb.COMPILE_FLAGS)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def EXPORTS section.

    Same EXPORTS grammar as tools/genuine_build.py (plain, MSVC-decorated and
    alias names), plus the ABSENT keyword: the reference build writes
    `X @ n NONAME ABSENT` for an ordinal it deliberately leaves empty, and that
    is the def's own statement that the slot has no body.  A dropped line would
    shift every later ordinal, so an unparseable line is fatal, never ignored.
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
        m = gb.DEF_LINE_RE.match(code)
        if not m:
            raise SystemExit(f"{path}:{lineno}: unparseable EXPORTS line: {code!r}")
        fields = code.split()
        entries.append((int(m.group("ord")), m.group("name"),
                        "ABSENT" in fields))
    entries.sort(key=lambda e: e[0])
    if not entries:
        raise SystemExit(f"no exports parsed from {path}")
    return entries


def nm_set(*args):
    r = run("nm", *args)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if parts:
            out.add(parts[-1])
    return out


def defined_symbols(objs):
    return nm_set("--defined-only", *objs)


def undefined_in(objs):
    return nm_set("-u", *objs)


def provider_exports():
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        out.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return out


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def text_end(elf):
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


ENTRY_STUB = """
/* Generated by genuine/apstart/build_apstart.py: DLL entry stub.  The genuine
   APSTART image is a resident DLL with no E32Dll entry of its own (apstart.mmp
   declares TARGETTYPE DLL and no entrypoint); a resident DLL's work is done on
   demand through its exports. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""


def build(compile_only=False):
    mod = MODULE
    name = mod["name"]
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES)
    sources = [mod["srcpath"] / s for s in mod["sources"]] + \
        sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs)
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":                       # libgcc
            continue
        for key, table in providers:
            if key != name and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    if compile_only:
        for s in stubs:
            print(f"    stub {s}")
        return None
    # The port glue under imports/ is expected to cover every dependency the
    # providers do not; a leftover stub means a gap was filled silently.
    if stubs:
        raise SystemExit(f"[{name}] undefined symbols with no genuine provider "
                         f"and no manual stub: {stubs}")
    (OBJ / f"{name}_stubs.json").write_text(
        json.dumps({"module": name, "stubs": stubs}, indent=1) + "\n")

    exports = def_entries(mod["def"])
    defined = defined_symbols(objs)
    missing = [(o, n, ab) for o, n, ab in exports if n not in defined]
    traps = [(o, n, ab) for o, n, ab in missing
             if ab or n.startswith(NO_SOURCE_TRAP_PREFIXES)]
    fatal = [(o, n, ab) for o, n, ab in missing
             if not ab and not n.startswith(NO_SOURCE_TRAP_PREFIXES)]
    if fatal:
        raise SystemExit(f"[{name}] exports with no implementing symbol and no "
                         f"trap policy: {[(o, n) for o, n, _ in fatal][:8]}")

    extra_objs = []
    if traps:
        body = [f"/* Generated by genuine/apstart/build_apstart.py: unimplemented "
                f"genuine export slots (see NO_SOURCE_TRAP_PREFIXES). */\n"
                ".section .text\n"]
        seen = set()
        for ordinal, exp, _ in traps:
            if exp in seen:
                continue
            seen.add(exp)
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name, "def": str(mod["def"]),
         "trapped": [{"ordinal": o, "name": n, "absent": ab}
                     for o, n, ab in traps]}, indent=1) + "\n")
    print(f"[{name}] {len(traps)} export slot(s) trapped "
          f"({len(exports) - len(traps)} implement a genuine body)")

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{name}] export pad asm failed")

    entry_obj = write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)
    thunk_body = ["/* Generated by genuine/apstart/build_apstart.py: PE2 import "
                  "thunks, one per import slot. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{name}_thunks.S", "".join(thunk_body))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    # variant/qemu_variant.h KE32MaxImportDlls -- checked here so a new provider
    # fails with the reason and the block list, not with pack_multi's bare
    # "count out of range".
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise SystemExit(
            f"[{name}] {len(blocks)} provider blocks "
            f"({', '.join(k for k, _ in blocks)}) exceed the loader's "
            f"KE32MaxImportDlls={K_MAX_IMPORT_DLLS}")
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    # ../link_dll_apstart.ld: same layout as the other genuine DLL chunks, with
    # .init_array/.ctors discarded (see the .ld's comment).
    script = HERE / "link_dll_apstart.ld"
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + extra_objs

    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")

    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots / {len(blocks)} provider(s))")

    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script), "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp, _ in exports:
        if exp not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} has no ELF "
                             f"symbol (not implemented, not trapped)")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                     mod["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, mod["uid2"],
                                  mod["uid3"]))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96, max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{name}] exports={len(targets)} dir at code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    out = build(args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[apstart] e32read rejected {out}")
        print("[apstart] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
