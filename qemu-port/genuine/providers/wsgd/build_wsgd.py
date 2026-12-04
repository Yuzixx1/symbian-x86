#!/usr/bin/env python3
"""build_wsgd.py -- build the GENUINE WSGRAPHICDRAWER.DLL provider.

This is the provider the window server imports 29 slots from.  variant/
e32load.cpp resolves a PE2 import block by normalising the DLL name it carries
(`ResidentKeyFromImportName`: stop at '.'/'{'/'[', lower-case) and then reading
"\\<KEY uppercased>.DLL" from the boot volume (ResidentLoad, e32load.cpp:755),
so an image that imports `wsgraphicdrawer.dll` needs `WSGRAPHICDRAWER.DLL` in
genuine/build/.  That is the file this script produces.

Genuine, read-only inputs:

  upstream-symbian/oss.FCL.sf.os.graphics/windowing/windowserver/
    group/wsgraphicdrawer_nonnga.mmp   TARGET wsgraphicdrawer_nonnga.dll
                                       (WINS/non-GCE: wsgraphicdrawer.dll)
                                       UID 0x1000008D 0x10281920
                                       DEFFILE GRAPHICDRAWER.DEF  <- dangling
                                       SOURCEPATH ../nonnga/graphicdrawer (7)
                                       LIBRARY euser ecom bitgdi estor
    group/wsgraphicdrawerlib.mmp       TARGETTYPE implib, same UID/DEFFILE:
                                       the client import library, i.e. the same
                                       export set reached by clients.
    group/wsgraphicdrawer_switch.mmp   WINS+SYMBIAN_BUILD_GCE only: the thin
                                       forwarding DLL `wsgraphicdrawer.dll`
                                       built from wins_switching/
                                       wsgraphicdrawerswitch.cpp against
                                       WsGraphicDrawerSwitch.def.  NOT built
                                       here: it forwards to the nonnga/nga
                                       units through the emulator's DLL switch
                                       table, and this port's WSERV links the
                                       classic export set.
    eabi/GRAPHICDRAWERU.DEF            105 EABI (Itanium/GCC-mangled) exports --
                                       the real export ORDER, because the MMP
                                       DEFFILE GRAPHICDRAWER.DEF is the
                                       SDK/platform copy and is not in the tree
                                       (docs/GUI_BUILD_PATH_AUDIT.md: "MMP
                                       names such as fbserv.def ... are dangling
                                       -- the build must supply its own export
                                       maps from the U defs").
    bwins/WsGraphicDrawerSwitchU.def   82..84 `call_vector_N` stubs: the WINS
                                       *client* view of the GCE switch DLL.  Its
                                       ordinal N is a call_vector index, not a
                                       drawer function, and its ordering follows
                                       bwins/GRAPHICDRAWERU.DEF (MSVC mangling),
                                       so it must NOT be used as the export map
                                       for an EABI image -- see --verify-defs.
    eabi/wsgdcovu.def                  8 exports of wsgdcov.dll (UID
                                       0x10281E20, group/wsgdcov.mmp,
                                       test/t_gdcoverage) -- a *different* DLL,
                                       not this provider.

Conventions are inherited, not re-invented:

  * compile flags, define set, include roots, CODE_BASE, parse_def, link
    scripts      -- tools/genuine_build.py (the proven genuine-source pipeline)
  * PE2 packing with N provider import blocks   -- genuine/pack_multi.py
  * export-directory patch + DLL UID/flags/CRC   -- genuine_build.patch_exports
    (the same sequence genuine/gdi/build_gdi.py and genuine/providers/
    build_providers.py use for GDI/BITGDI/FBSCLI/HAL/SG)

Nothing here writes outside qemu-port/genuine/providers/wsgd/ (inc/, obj/,
imports/) and qemu-port/genuine/build/WSGRAPHICDRAWER.DLL.  kernelhwsrv/ and the
upstream clones are compiled, never edited.

Usage (from qemu-port/):
  python3 genuine/providers/wsgd/build_wsgd.py                # build
  python3 genuine/providers/wsgd/build_wsgd.py --compile-only # undefined scan
  python3 genuine/providers/wsgd/build_wsgd.py --verify-defs  # def cross-check
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/providers/wsgd
PROVIDERS = HERE.parent                         # qemu-port/genuine/providers
PORT = HERE.parent.parent.parent                # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/link scripts)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

W = UP / "windowing" / "windowserver"
DRAWER = W / "nonnga" / "graphicdrawer"
GDI = UP / "graphicsdeviceinterface" / "gdi"
BITGDI = UP / "graphicsdeviceinterface" / "bitgdi"
FBS = UP / "fbs" / "fontandbitmapserver"
SCREENDRIVER = UP / "graphicsdeviceinterface" / "screendriver"
COMMONGFX = UP / "graphicsutils" / "commongraphicsheaders" / "inc"
HAL = KH / "halservices" / "hal"

KEY = "wsgraphicdrawer"
OUT_NAME = "WSGRAPHICDRAWER.DLL"

# --- the export map -------------------------------------------------------
# wsgraphicdrawer_nonnga.mmp DEFFILE GRAPHICDRAWER.DEF is dangling; the EABI
# distribution ships the same export set as eabi/GRAPHICDRAWERU.DEF with the
# Itanium mangling this toolchain produces, so every .def line is both a name
# and a position (ordinal-by-position: E32 has no name table).
DEF = W / "eabi" / "GRAPHICDRAWERU.DEF"
# Cross-check inputs only; never used to build (see --verify-defs).
DEF_ALT = {
    "bwins/GRAPHICDRAWERU.DEF": W / "bwins" / "GRAPHICDRAWERU.DEF",
    "bwins/WsGraphicDrawerSwitchU.def": W / "bwins" / "WsGraphicDrawerSwitchU.def",
    "eabi/wsgdcovu.def": W / "eabi" / "wsgdcovu.def",
}

# --- casefold include tree -------------------------------------------------
# Genuine sources spell includes as "Graphics/WSGRAPHICDRAWER.H",
# <Graphics/WSGRAPHICDRAWERINTERFACE.H>, <bitstd.h>, "W32STDGRAPHIC.H",
# "../SERVER/w32cmd.h" ...  The epoc32/include layout is reconstructed as a
# symlink tree (generated, never committed) so every spelling resolves on a
# case-sensitive filesystem.
CASEFOLD_DIRS = {
    "": [W / "inc", W / "inc" / "openwfc", W / "inc" / "Graphics",
         W / "inc" / "Graphics" / "openwfc", W / "SERVER",
         W / "SERVER" / "openwfc", DRAWER,
         GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
         GDI / "lookuptable", COMMONGFX,
         EKA / "include", HAL / "inc",
         # <f32file.h>: gdi.h (pulled in by w32std.h -> bitdev.h -> fbs.h)
         # names RFs, and the file server headers ship with the kernel clone.
         KH / "userlibandfileserver" / "fileserver" / "inc"],
    "graphics": [W / "inc" / "Graphics", W / "inc" / "Graphics" / "openwfc",
                 W / "inc" / "openwfc", GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc", COMMONGFX],
    "Graphics": [W / "inc" / "Graphics", W / "inc" / "Graphics" / "openwfc",
                 W / "inc" / "openwfc", GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc", COMMONGFX],
    "graphics/openwfc": [W / "inc" / "Graphics" / "openwfc", W / "inc" / "openwfc"],
    "Graphics/openwfc": [W / "inc" / "Graphics" / "openwfc", W / "inc" / "openwfc"],
    "openwfc": [W / "inc" / "openwfc", W / "inc" / "Graphics" / "openwfc"],
    "graphics/gdi": [GDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "wserv": [W / "inc"],
}

# --- the image ------------------------------------------------------------
MODULE = {
    "key": KEY,
    "out": OUT_NAME,
    # wsgraphicdrawer_nonnga.mmp / wsgraphicdrawerlib.mmp / wsgraphicdrawer_switch.mmp
    # all declare `UID 0x1000008D 0x10281920`.
    "uid2": 0x1000008D, "uid3": 0x10281920,
    "def": DEF,
    "srcpath": DRAWER,
    "sources": ["graphicdrawer.cpp", "graphicdrawerarray.cpp",
                "graphicdrawerfactory.cpp", "graphicdrawerenvironment.cpp",
                "graphicmsgbuf.cpp", "wsplugin.cpp", "wsrenderstage.cpp"],
    "incs": [DRAWER, W / "inc", W / "SERVER"],
    # wsgraphicdrawer_nonnga.mmp: LIBRARY euser.lib ecom.lib bitgdi.lib estor.lib.
    # ECOM has no source/.def here, so imports/ecom_shims.cpp stands in and the
    # header is force-included (the upstream files never include <ecom.h>).
    "extra_flags": ["-include", "ecom.h"],
    # RTTI stays off (tools/genuine_build.py's -fno-rtti), like every other
    # genuine graphics image in this port: the .def also exports four `_ZTI*`
    # typeinfo objects (ordinals 49, 50, 99, 100) that only an RTTI-enabled
    # build emits, and they are trapped instead (NO_SOURCE_TRAP_PREFIXES,
    # documented in README.md).  The four `_ZTV*` vtables in the same block
    # (51, 52, 101, 102) ARE emitted by -fno-rtti, because virtual dispatch
    # needs them; that is why only `_ZTI` is trapped.
}

# Provider DLLs this image may import from, in PE2 block order.  Each entry is
# a genuine EABI/gcc .def of a DLL that is resident at boot in this port
# (genuine/build/EUSER.DLL is prebuilt; GDI/BITGDI/FBSCLI are built by
# genuine/gdi/build_gdi.py).  The provider itself is skipped: a DLL never
# imports from its own image.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
]

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# 64-bit arithmetic helpers gcc emits calls to on i386 (-m32).  The link pulls
# libgcc.a in after the objects (see libgcc()), so these resolve inside the
# image and are not provider imports.
LIBGCC_SYMBOLS = frozenset((
    "__divdi3", "__moddi3", "__udivdi3", "__umoddi3", "__muldi3",
    "__ashldi3", "__lshrdi3", "__ashrdi3",
))

# Genuine export slots that no source in this tree implements.  Keeping the
# slot (trapped) is what preserves every later ordinal; dropping one would
# shift the whole export table.  For this provider that is exactly the four
# `_ZTI*` typeinfo objects of the -fno-rtti build (49, 50, 99, 100);
# NO_SOURCE_EXPORTS stays empty because the shipped 7 sources are the complete
# nonnga/graphicdrawer unit.
NO_SOURCE_TRAP_PREFIXES = ("_ZTI", "_ZTS")
NO_SOURCE_EXPORTS = frozenset()


def run(*args, **kw):
    # The harness exports an LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++; inheriting it breaks the host cc1plus.  Strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def build_include_tree():
    """Recreate the epoc32/include layout as a lowercase symlink tree."""
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        for srcdir in dirs:
            if not srcdir.is_dir():
                raise SystemExit(f"missing include source dir: {srcdir}")
            for f in srcdir.iterdir():
                if not f.is_file():
                    continue
                for alias in (f.name, f.name.lower(),
                              f.stem + f.suffix.lower()):
                    link = d / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())
    # The substitute headers (imports/inc) are mirrored with their directory
    # structure under names no real header already provides.
    src_inc = IMPORTS / "inc"
    if src_inc.exists():
        for f in sorted(src_inc.rglob("*")):
            if not f.is_file():
                continue
            d = INC_GEN / f.relative_to(src_inc).parent
            d.mkdir(parents=True, exist_ok=True)
            for alias in (f.name, f.name.lower()):
                link = d / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())


def includes_for():
    return [INC_GEN] + list(MODULE["incs"]) + list(gb.GENUINE_INCLUDES) + \
        [IMPORTS / "inc"]


def compile_flags():
    flags = list(gb.COMPILE_FLAGS)
    if MODULE.get("rtti"):
        flags = [f for f in flags if f != "-fno-rtti"] + ["-frtti"]
    return flags


def compile_one(src, obj, incs, defines, flags=None, extra=()):
    suffix = src.suffix
    if suffix.lower() in (".cpp", ".cc", ".cxx", ".c"):
        cc = "g++"
    elif suffix.lower() == ".c":
        cc = "gcc"
    else:
        cc = "gcc"
    cmd = [cc] + list(flags or gb.COMPILE_FLAGS) + list(extra)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    r = run(*cmd)
    if r.returncode:
        raise SystemExit(f"compile failed: {src}")


def defined_symbols(objs):
    r = run("nm", "--defined-only", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines()
            if line.strip() and not line.endswith(":")}


def undefined_in(objs):
    r = run("nm", "-u", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines()
            if line.strip() and not line.endswith(":")}


def provider_tables():
    """[(key, {mangled name: 1-based ordinal})] from the genuine .def files."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if key == MODULE["key"]:
            continue
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        tables.append((key, {name: ordinal
                             for ordinal, name in gb.parse_def(deff)}))
    return tables


def trappable(symbol):
    return symbol.startswith(NO_SOURCE_TRAP_PREFIXES) or \
        symbol in NO_SOURCE_EXPORTS


def text_end(elf):
    """End offset (from CODE_BASE) of the .text section of a linked ELF."""
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def elf_symbols(blob):
    """{name: (value, shndx)} from an ELF32-i386 symbol table."""
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, info, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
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
/* Generated by build_wsgd.py: DLL entry stub.  The E32 header needs an entry
   offset inside the code section; a DLL's real work is done on demand. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    r = run("gcc", "-m32", "-c", str(path), "-o", str(obj))
    if r.returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def compile_objects(incs, defines, flags, extra):
    sources = [MODULE["srcpath"] / s for s in MODULE["sources"]] + \
        sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{KEY}_{src.stem}_{i}.o"
        print(f"[{KEY}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines, flags, extra)
        objs.append(obj)
    return objs


def build(compile_only=False):
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES)
    flags = compile_flags()
    extra = MODULE["extra_flags"]

    objs = compile_objects(incs, defines, flags, extra)
    defined = defined_symbols(objs)
    undef = undefined_in(objs) - defined

    # Provider resolution: EUSER first, then the genuine graphics DLLs the port
    # already builds.  Anything left must come from a stub in imports/.
    providers = provider_tables()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports = []
    unknown = []
    for sym in sorted(undef):
        if sym in LIBGCC_SYMBOLS:                   # 64-bit arithmetic helpers
            continue
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (order[i[1]], i[0]))
    print(f"[{KEY}] undefined={len(undef)} imports={len(imports)} "
          f"other={len(unknown)}")
    for s in unknown:
        print(f"    {s}")
    if compile_only:
        return None
    if unknown:
        raise SystemExit(f"[{KEY}] unresolved symbols with no provider: "
                         f"{unknown[:8]}")

    # -- exports: the genuine eabi .def, positional ------------------------
    exports = gb.parse_def(MODULE["def"])
    missing = [(o, n) for o, n in exports if n not in defined]
    traps = [(o, n) for o, n in missing if trappable(n)]
    fatal = [(o, n) for o, n in missing if not trappable(n)]
    if fatal:
        raise SystemExit(f"[{KEY}] exports with no source and no trap policy: "
                         f"{fatal[:8]} (add them to NO_SOURCE_EXPORTS with a "
                         f"reason)")
    extra_objs = []
    if traps:
        body = ["/* Generated by build_wsgd.py: genuine export slots no source "
                "in this tree implements. */\n.section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{KEY}_traps.S", "".join(body)))
        print(f"[{KEY}] {len(traps)} export slot(s) trapped: "
              + ", ".join(f"{o}:{n}" for o, n in traps))
    (OBJ / f"{KEY}_traps.json").write_text(json.dumps(
        {"module": KEY, "def": str(MODULE["def"]),
         "trapped": [{"ordinal": o, "name": n} for o, n in traps]}, indent=1)
        + "\n")

    pad = OBJ / f"{KEY}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{KEY}_export_pad.o"
    compile_one(pad, pad_obj, incs, defines, flags)
    entry_obj = write_asm(OBJ / f"{KEY}_entry.S", ENTRY_STUB)

    # One thunk per import slot, in IAT order: the thunk jumps through the PE2
    # slot, which the loader overwrites with that provider's export address.
    thunks = ["/* Generated by build_wsgd.py: PE2 import thunks. */\n"
              ".section .text\n"]
    for sym, _, _ in imports:
        thunks.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                      f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunks.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{KEY}_thunks.S", "".join(thunks))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    print(f"[{KEY}] import blocks: "
          + (", ".join(f"{k}:{len(v)}" for k, v in blocks) or "none"))

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + extra_objs

    # -- pass 1: measure .text (IAT slots are ABS symbols, not yet defined) --
    pass1 = OBJ / f"{KEY}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] \
        + [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{KEY}] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{KEY}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slot(s) from {len(blocks)} provider(s))")

    # -- final link: IAT slots are absolute symbols at CODE_BASE+iat_start ---
    elf = OBJ / f"{KEY}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4*k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{KEY}] final link failed")

    # -- export directory: every .def line -> its symbol's code offset -------
    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        if exp not in symbols:
            raise SystemExit(f"[{KEY}] export {ordinal} {exp!r} has no ELF "
                             f"symbol in the linked image")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{KEY}] export {ordinal} {exp} at code+"
                             f"{target:#x} outside the code region "
                             f"[0,{iat_start:#x})")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{KEY}] export pad overlaps the IAT")

    # -- pack: PE2 image with N provider blocks, then make it a DLL ----------
    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=MODULE["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, MODULE["uid2"],
                     MODULE["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, MODULE["uid2"],
                                  MODULE["uid3"]))
    flags_w, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags_w | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / OUT_NAME
    out.write_bytes(blob)
    (OBJ / f"{KEY}_exports.json").write_text(json.dumps(
        {"module": KEY, "def": str(MODULE["def"]),
         "key": KEY, "file": str(out),
         "export_dir_off": export_dir_off,
         "iat_start": iat_start,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports],
         "exports": [{"ordinal": o, "name": n, "target": t}
                     for (o, n), t in zip(exports, targets)]}, indent=1) + "\n")
    print(f"[{KEY}] exports={len(targets)} dir at code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def verify_defs():
    """Prove the export map choice against the other shipped .def files.

    Prints the ordinal-by-ordinal relationship between the EABI def used for the
    build and the two lookalikes so a reviewer can see why they cannot be the
    export map: `bwins/WsGraphicDrawerSwitchU.def` names 84 `call_vector_N`
    slots (the WINS GCE switch DLL's forwarding indices, ordered by the *MSVC*
    mangled names in bwins/GRAPHICDRAWERU.DEF), and `eabi/wsgdcovu.def` is the
    export set of a different DLL (wsgdcov.dll, UID 0x10281E20).
    """
    main_names = {o: n for o, n in gb.parse_def(DEF)}
    print(f"{DEF.relative_to(W)}: {len(main_names)} exports "
          f"(1..{max(main_names)})")
    for label, path in DEF_ALT.items():
        alt = {o: n for o, n in gb.parse_def(path)}
        same = [o for o in alt if main_names.get(o) == alt[o]]
        print(f"  {label}: {len(alt)} exports, {len(same)} positions identical "
              f"to the EABI map")
        if label.endswith("SwitchU.def"):
            print("    -> call_vector ordinal indices, not drawer symbols: "
                  f"e.g. @1 is {main_names[1]} in EABI but {alt[1]!r} here")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report undefined symbols only")
    ap.add_argument("--verify-defs", action="store_true",
                    help="cross-check the export map against the other .def "
                         "files and exit")
    args = ap.parse_args()
    if args.verify_defs:
        return verify_defs()

    out = build(args.compile_only)
    if not out:
        return 0
    r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
    if r.returncode:
        raise SystemExit(f"[{KEY}] e32read rejected {out}")
    print(f"[{KEY}] e32read: OK")
    print(f"OK {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
