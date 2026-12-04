#!/usr/bin/env python3
"""build_apsexe.py -- build the GENUINE APSEXE.EXE launcher as a PE2 E32 EXE.

Source is the unmodified upstream file set named by the real MMP in
upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture (read-only):

  group/APSEXE.MMP
      TARGET        apsexe.exe
      TARGETTYPE    EXE
      UID           0x1000008D 0x10003A3F
      SOURCEPATH    ../apsexe
      SOURCE        APSMAIN.CPP
      LIBRARY       euser.lib apserv.lib
      epocstacksize 0x3000
      deffile       (none stated -> no export directory; the port loader
                     rejects exports on non-DLL images anyway,
                     variant/e32load.cpp:407)

APSEXE is the process launcher for the AppArc server: E32Main() is one line,
`return ApaServThreadStart();` (apsexe/APSMAIN.CPP).  ApaServThreadStart is
declared in inc/APASVST.H with a default NULL argument, so the call site
mangles to _Z18ApaServThreadStartPv -- apserv_legacyu.def ordinal 34, the same
def the genuine APSERV.DLL (build/APSERV.DLL) exports it from.  APSERV's
thread function then creates the `!AppListServer` server; APSTART.DLL is only
the starter library (its CApaAppStart is driven by SYSAGT/SysStart), which the
completed APSTART worker confirmed.

Providers follow the MMP's LIBRARY line, each with its genuine eabi .def:
EUSER (kernel/eka/bx86gcc/euseru.def) and APSERV (eabi/apserv_legacyu.def).

Conventions (compile flags, define set, include roots, parse_def, CODE_BASE)
are imported from tools/genuine_build.py; PE2 packing with N provider import
blocks is genuine/pack_multi.py; the two-pass link (pass 1 finds the .text end
so the IAT can follow the code) is the one genuine/aplist and genuine/ecom
use.  The EXE startup is the port's user/start.S + user/runtime.c: _start
calls app_main(), which is the only glue this chunk adds (imports/port_shims.cpp
-- the same one-line E32Main trampoline ecom/port_entry.cpp uses for
ECOMSERVER).  The MMP's epocstacksize 0x3000 is stamped into the header's
stack field (pack_multi hardcodes 8192; tools/elf2e32.py:109).

Port glue (this chunk's only non-upstream code, all under genuine/apsexe/):
  imports/port_shims.cpp -- app_main(): calls the genuine E32Main and returns
  its code to start.S's process_exit.  Nothing else: APSMAIN.CPP needs no
  missing headers (inc/APASVST.H is upstream) and no C++ runtime.

Usage (from qemu-port/):
  python3 genuine/apsexe/build_apsexe.py                # build + e32read
  python3 genuine/apsexe/build_apsexe.py --compile-only # compile + report only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/apsexe
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UPAPP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (compile flags/defines)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (variant/qemu_variant.h)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KExecutableImageUidValue,
)

AARCH = UPAPP / "appfw" / "apparchitecture"
APSEXE_SRC = AARCH / "apsexe"

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree ---------------------------------------------------
# APSMAIN.CPP includes "APASVST.H" (AARCH/inc, which declares
# ApaServThreadStart and pulls <e32std.h>); the traces dir is on the MMP's
# userinclude line.  Generated epoc32/include-style symlink tree, exactly as
# genuine/apstart/build_apstart.py builds one.
CASEFOLD_DIRS = [
    AARCH / "inc",
    AARCH / "traces",
    APSEXE_SRC,
    EKA / "include",
    IMPORTS / "inc",
]

MODULE = {
    "name": "apsexe",
    # APSEXE.MMP: TARGET apsexe.exe, TARGETTYPE EXE, UID 0x1000008D
    # 0x10003A3F, SOURCEPATH ../apsexe, SOURCE APSMAIN.CPP, LIBRARY euser.lib
    # apserv.lib, epocstacksize 0x3000, no deffile statement.
    "uid2": 0x1000008D, "uid3": 0x10003A3F,
    "mmp": AARCH / "group" / "APSEXE.MMP",
    "srcpath": APSEXE_SRC,
    "sources": ["APSMAIN.CPP"],
    "incs": [AARCH / "inc", AARCH / "traces", APSEXE_SRC],
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider images, in import-block resolution order -- exactly the MMP's
# LIBRARY line (euser.lib apserv.lib), each with its genuine eabi .def.
# APSERV's def is apserv_legacyu.def: APSERV.MMP's non-UIF branch (the one
# build/APSERV.DLL was built from) uses apserv_legacy.def, so its ordinals are
# that def's.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("apserv", AARCH / "eabi" / "apserv_legacyu.def"),
]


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
    INC_GEN.mkdir(parents=True, exist_ok=True)
    for srcdir in CASEFOLD_DIRS:
        if not srcdir.is_dir():
            raise SystemExit(f"missing include source dir: {srcdir}")
        files = sorted((f for f in srcdir.iterdir() if f.is_file()),
                       key=lambda p: (p.name, str(p)))
        # Exact spellings claim their own name first, then case-folded aliases
        # fill in what is left, so a file never wins a folded name by readdir
        # order over the real header that carries it.
        for f in files:
            link = INC_GEN / f.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(f.resolve())
        for f in files:
            for alias in (f.name.lower(), f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix,
                          f.stem.upper() + f.suffix.upper()):
                link = INC_GEN / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())


def includes_for(mod):
    return list(mod["incs"]) + [INC_GEN, IMPORTS / "inc"] + \
        list(gb.GENUINE_INCLUDES)


def compiler_for(src):
    if src.suffix in (".cpp", ".cc", ".cxx", ".C"):
        return "g++"
    return "gcc"


def compile_one(src, obj, incs, defines):
    cmd = [compiler_for(src)] + list(gb.COMPILE_FLAGS)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")
    return Path(obj)


def nm_set(*args):
    r = run("nm", *args)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if parts:
            out.add(parts[-1])
    return out


def provider_exports():
    out = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        out.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return out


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
                result[name] = value
    return result


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def epocstacksize(mmp):
    """The MMP's epocstacksize statement (0x3000 for APSEXE), else 8192."""
    text = mmp.read_text(errors="replace")
    m = re.search(r"(?im)^\s*epocstacksize\s+(\S+)", text)
    return int(m.group(1), 0) if m else 8192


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
        objs.append(compile_one(src, obj, incs, defines))

    # The port's EXE startup: user/start.S (_start -> call app_main ->
    # call process_exit) + user/runtime.c (process_exit and the executive
    # wrappers).  app_main itself is this chunk's port glue.
    for src in (PORT / "user" / "start.S", PORT / "user" / "runtime.c"):
        print(f"[{name}] compile port startup {src.name}", flush=True)
        objs.append(compile_one(src, OBJ / f"{name}_port_{src.stem}.o",
                                incs, defines))

    undef = nm_set("-u", *[str(o) for o in objs]) - \
        nm_set("--defined-only", *[str(o) for o in objs])
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":                       # libgcc
            continue
        for key, table in providers:
            if sym in table:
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
        json.dumps({"module": name, "stubs": stubs,
                    "imports": [{"symbol": s, "provider": p, "ordinal": o}
                                for s, p, o in imports]}, indent=1) + "\n")

    # An EXE exports nothing: APSEXE.MMP has no deffile statement, and the
    # port loader rejects export directories on non-DLL images
    # (variant/e32load.cpp:407).
    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    # Spell the APSERV provider name the way genuine petran PE2 blocks do --
    # "<key>{<uid3>}.dll" (EUSER already gets its byte-for-byte petran name
    # from elf2e32.pe2_dll_name).  The loader keys only the token before '{'
    # (variant/e32load.cpp ResidentKeyFromImportName), so this still resolves
    # to \APSERV.DLL -- and with one short-named block the plain spelling
    # would give a 20-byte import section, below the 22-byte floor both
    # variant/e32load.cpp:528 and tools/e32read.py enforce.
    blocks = [(("apserv{10003a3e}" if p == "apserv" else p), ords)
              for p, ords in blocks]
    # variant/qemu_variant.h KE32MaxImportDlls -- checked here so a new
    # provider fails with the reason and the block list, not with pack_multi's
    # bare "count out of range".
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise SystemExit(
            f"[{name}] {len(blocks)} provider blocks "
            f"({', '.join(k for k, _ in blocks)}) exceed the loader's "
            f"KE32MaxImportDlls={K_MAX_IMPORT_DLLS}")
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    thunk_body = ["/* Generated by genuine/apsexe/build_apsexe.py: PE2 import "
                  "thunks, one per import slot. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{name}_thunks.S", "".join(thunk_body))

    # ../link_exe_apsexe.ld: the loader-visible EXE layout (code 0x400000,
    # data 0x500000), C++ static initialisers discarded (no crt in this port,
    # no PE2 section for them).
    script = HERE / "link_exe_apsexe.ld"
    all_objs = objs + [thunk_obj]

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
    entry, = struct.unpack_from("<I", elf.read_bytes(), 24)
    if symbols.get("_start") != entry:
        raise SystemExit(f"[{name}] ELF entry {entry:#x} is not _start")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"],
                                     secure_id=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KExecutableImageUidValue, mod["uid2"],
                     mod["uid3"],
                     uid_checksum(KExecutableImageUidValue, mod["uid2"],
                                  mod["uid3"]))
    # pack_multi hardcodes an 8192-byte stack; the MMP's epocstacksize is the
    # genuine parameter, so stamp it into the header's stack field (offset 64,
    # see e32read.py's "<6i" at 48).  The CRC below is recomputed afterwards.
    stack = epocstacksize(mod["mmp"])
    struct.pack_into("<i", blob, 64, stack)
    print(f"[{name}] epocstacksize {stack:#x} stamped at header+64")
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.EXE"
    out.write_bytes(blob)
    print(f"[{name}] exports=0 (EXE) iat={iat_start:#x} -> {out} "
          f"({len(blob)} bytes)")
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
            raise SystemExit(f"[apsexe] e32read rejected {out}")
        print("[apsexe] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
