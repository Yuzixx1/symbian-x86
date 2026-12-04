#!/usr/bin/env python3
"""build_providers.py -- build the three GENUINE provider DLLs the GUI boot needs.

variant/e32load.cpp resolves a PE2 import block's provider by normalising the
import DLL name it carries (`ResidentKeyFromImportName`: stop at '.'/'{'/'[',
lower-case) and then reading "\\<KEY uppercased>.DLL" from the boot volume
(`ResidentLoad`, e32load.cpp:752).  The GUI servers import from three providers
that no chunk had built yet, so FBSERV died with "provider sg unavailable r=-1"
and WSERV with "provider hal unavailable r=-1":

  key              image              genuine source (read-only)        exports
  ---------------  -----------------  ---------------------------------  -------
  hal              HAL.DLL            kernelhwsrv/halservices/hal/src    eabi/halu.def (6)
  sg               SG.DLL             upstream .../graphicsresourceserv  eabi/sgresourceu.def (14)
  wsgraphicdrawer  WSGRAPHICDRAWER.DLL upstream .../windowserver/nonnga  eabi/GRAPHICDRAWERU.DEF (105)

The MMPs that build these images are `halservices/hal/src/hal_lib.mmp` +
`eabi_hal_gcc_lib.mmp` (linkas hal.dll), `graphicsresourceinterface/group/
sgresource_lib.mmp` + `graphicsresourceimplementation/group/sgresource_sw.mmp`
(LINKAS sgresource.dll) and `windowserver/group/wsgraphicdrawer_nonnga.mmp`
(TARGET wsgraphicdrawer.dll).  The MMP `DEFFILE` names (hal.def,
sgresource.def, GRAPHICDRAWER.DEF) are the SDK/platform copies and are dangling
here, so the export order comes from the `{eabi}` files above -- the Itanium
mangled GCC names, i.e. exactly the mangling this toolchain produces, so every
.def line resolves to an ELF symbol with no alias table.

Conventions are inherited, not re-invented:

  * compile flags, define set, include roots, CODE_BASE, parse_def, link
    scripts  -- tools/genuine_build.py (the proven genuine-source pipeline)
  * PE2 packing with N provider import blocks -- genuine/pack_multi.py
  * export-directory patch + DLL UID/flags/CRC       -- genuine_build.patch_exports
    (the same sequence genuine/gdi/build_gdi.py uses for GDI/BITGDI/FBSCLI)

Nothing here writes outside qemu-port/genuine/providers/ (inc/, obj/) and
qemu-port/genuine/build/ (the three DLLs); kernelhwsrv/ and the upstream
clones are compilations, never edits.

Usage (from qemu-port/):
  python3 genuine/providers/build_providers.py                # all three
  python3 genuine/providers/build_providers.py --module hal   # one (repeatable)
  python3 genuine/providers/build_providers.py --compile-only # undefined scan
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/providers
PORT = HERE.parent.parent                       # qemu-port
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

HAL = KH / "halservices" / "hal"
SG = UP / "graphicsresourceservices"
W = UP / "windowing" / "windowserver"
GDI = UP / "graphicsdeviceinterface" / "gdi"
BITGDI = UP / "graphicsdeviceinterface" / "bitgdi"
FBS = UP / "fbs" / "fontandbitmapserver"
SCREENDRIVER = UP / "graphicsdeviceinterface" / "screendriver"

# --- casefold include tree -------------------------------------------------
# Symbian includes are case-insensitive; this tree is a symlink farm under a
# lowercase name, a lowercased extension and the exact spelling, because the
# genuine sources mix all three ("Graphics/WSGRAPHICDRAWER.H",
# <graphics/remotegcutils.h>, <sgresource/sgimage.h>).  Generated, not
# committed: `inc/` is a build artifact of this script.
ROOT_INC_DIRS = [
    EKA / "include", HAL / "inc", SG / "graphicsresourceimplementation" / "inc",
    SG / "graphicsresourceinterface" / "inc", W / "inc", GDI / "inc",
    FBS / "inc", SCREENDRIVER / "inc", BITGDI / "inc", GDI / "lookuptable",
]
CASEFOLD_DIRS = {
    "": ROOT_INC_DIRS,
    # Both spellings of the epoc32/graphics/ service include directory.
    "graphics": [W / "inc", GDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
                 BITGDI / "inc", GDI / "lookuptable"],
    "Graphics": [W / "inc", GDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
                 BITGDI / "inc", GDI / "lookuptable"],
    "graphics/gdi": [GDI / "inc"],
    "Graphics/Gdi": [GDI / "inc"],
    "sgresource": [SG / "graphicsresourceinterface" / "inc"],
    "bitgdi": [BITGDI / "inc"],
}

# --- provider DLLs, in import-block resolution order ------------------------
# Each key is the provider name the PE2 import block records (elf2e32/
# pack_multi spell a non-EUSER provider "<key>.dll"); its ordinals come from
# the genuine EABI/gcc .def of the same distribution.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("hal", HAL / "eabi" / "halu.def"),
    ("sg", SG / "graphicsresourceinterface" / "eabi" / "sgresourceu.def"),
    ("wsgraphicdrawer", W / "eabi" / "GRAPHICDRAWERU.DEF"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("scdv", SCREENDRIVER / "eabi" / "SCDVU.DEF"),
]

# --- per-module build descriptions (from the MMPs) -------------------------
MODULES = {
    "hal": {
        "key": "hal",
        "out": "HAL.DLL",
        # hal_lib.mmp: uid 0x1000008d 0x100039e8 (eabi_hal_gcc_lib.mmp LINKS the
        # same UID to hal.dll).
        "uid2": 0x1000008D, "uid3": 0x100039E8,
        "def": HAL / "eabi" / "halu.def",
        # hal_main.cpp + userhal.cpp are the MMP SOURCEs; hal_values.cpp /
        # hal_config.cpp are halservices/hal/halcfg.pl output for the x86/PC
        # variant (config_qemu.hcf + values_qemu.hda), checked in under
        # genuine/hal/gen/ by the HAL+DM chunk and consumed read-only here.
        "sources": [HAL / "src" / "hal_main.cpp",
                    HAL / "src" / "userhal.cpp",
                    PORT / "genuine" / "hal" / "gen" / "hal_values.cpp",
                    PORT / "genuine" / "hal" / "gen" / "hal_config.cpp"],
        "incs": [HAL / "inc"],
    },
    "sg": {
        "key": "sg",
        "out": "SG.DLL",
        # sgresource.mmh (included by sgresource_sw.mmp): LINKAS sgresource.dll,
        # UID 0x1000008D 0x102872C5.
        "uid2": 0x1000008D, "uid3": 0x102872C5,
        "def": SG / "graphicsresourceinterface" / "eabi" / "sgresourceu.def",
        "sources": [SG / "graphicsresourceimplementation" / "src" / name
                    for name in ("sgdriver.cpp", "sgdrawable.cpp",
                                 "sgimage.cpp")],
        "incs": [SG / "graphicsresourceimplementation" / "inc",
                 SG / "graphicsresourceinterface" / "inc"],
    },
    "wsgraphicdrawer": {
        "key": "wsgraphicdrawer",
        "out": "WSGRAPHICDRAWER.DLL",
        # wsgraphicdrawer_nonnga.mmp: UID 0x1000008D 0x10281920.
        "uid2": 0x1000008D, "uid3": 0x10281920,
        "def": W / "eabi" / "GRAPHICDRAWERU.DEF",
        "sources": [W / "nonnga" / "graphicdrawer" / name
                    for name in ("graphicdrawer.cpp", "graphicdrawerarray.cpp",
                                 "graphicdrawerfactory.cpp",
                                 "graphicdrawerenvironment.cpp",
                                 "graphicmsgbuf.cpp", "wsplugin.cpp",
                                 "wsrenderstage.cpp")],
        "incs": [W / "inc", W / "nonnga" / "graphicdrawer"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Genuine export slots that no source in this tree implements.  Keeping the
# slot (trapped) is what preserves every later ordinal; dropping one would
# shift the whole export table.  A trapped slot is `push <ordinal>; jmp
# E32MissingExportTrap`, so a caller panics with the ordinal it asked for
# instead of landing in whatever code happened to follow.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI",       # typeinfo objects: the ARM/EABI build emitted them, and
    "_ZTS",       # these images are compiled -fno-rtti like gdi/bitgdi/fbscli
    "_ZTV",       # vtables whose key function lives in another image
)
# Per-module additions (filled in as the build proves which slots the shipped
# sources genuinely do not implement), each with the reason in the comment.
NO_SOURCE_EXPORTS = {
    "hal": frozenset(),

    "sg": frozenset(),

    "wsgraphicdrawer": frozenset(),
}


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
            if not srcdir.exists():
                raise SystemExit(f"missing include source dir: {srcdir}")
            for f in srcdir.iterdir():
                if not f.is_file():
                    continue
                for alias in (f.name, f.name.lower(),
                              f.stem + f.suffix.lower()):
                    link = d / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())
    # The provider substitute headers (imports/inc) are mirrored with their
    # directory structure (<kernel/hal_int.h>) under names no real header
    # already provides.
    src_inc = IMPORTS / "inc"
    if src_inc.exists():
        for f in sorted(src_inc.rglob("*")):
            if not f.is_file():
                continue
            d = INC_GEN / f.relative_to(src_inc).parent
            d.mkdir(parents=True, exist_ok=True)
            link = d / f.name.lower()
            if not link.exists() and not link.is_symlink():
                link.symlink_to(f.resolve())


def includes_for(mod):
    return [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
        [IMPORTS / "inc"]


def compile_flags(mod):
    flags = list(gb.COMPILE_FLAGS)
    if mod.get("rtti"):
        flags = [f for f in flags if f != "-fno-rtti"] + ["-frtti"]
    return flags


def compile_one(src, obj, incs, defines, flags=None):
    if src.suffix.upper() in (".CPP", ".CC", ".CXX", ".C") or \
            src.suffix == ".c" or src.suffix == ".S":
        cc = "g++" if src.suffix.upper() in (".CPP", ".CC", ".CXX", ".C") \
            else "gcc"
    else:
        cc = gb.compiler_for(src)
    cmd = [cc] + list(flags or gb.COMPILE_FLAGS)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-w", "-c", str(src), "-o", str(obj)]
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
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        tables.append((key, {name: ordinal
                             for ordinal, name in gb.parse_def(deff)}))
    return tables


def trappable(module, symbol):
    return symbol.startswith(NO_SOURCE_TRAP_PREFIXES) or \
        symbol in NO_SOURCE_EXPORTS.get(module, frozenset())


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


# The E32 header needs an entry offset inside the code section; a resident
# DLL's real work is done on demand through its exports.
ENTRY_STUB = """
/* Generated by build_providers.py: DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_providers.py: PE2 import thunks. */
.section .text
"""


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    r = run("gcc", "-m32", "-c", str(path), "-o", str(obj))
    if r.returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def build_module(name, mod, compile_only=False):
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    flags = compile_flags(mod)
    sources = list(mod["sources"]) + sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines, flags)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs)
    providers = provider_tables()
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":                       # libgcc
            continue
        for key, table in providers:
            if key != mod["key"] and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (order[i[1]], i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"other={len(unknown)}")
    for s in unknown:
        print(f"    {s}")
    if compile_only:
        return None
    if unknown:
        raise SystemExit(f"[{name}] unresolved symbols with no provider or "
                         f"stub: {unknown[:8]}")

    # -- exports: the genuine eabi .def, positional --------------------------
    exports = gb.parse_def(mod["def"])
    defined = defined_symbols(objs)
    missing = [(o, n) for o, n in exports if n not in defined]
    traps = [(o, n) for o, n in missing if trappable(name, n)]
    fatal = [(o, n) for o, n in missing if not trappable(name, n)]
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:8]} (add them to NO_SOURCE_EXPORTS[\"{name}\"] "
                         f"with a reason)")
    extra = []
    if traps:
        body = ["/* Generated by build_providers.py: genuine export slots no "
                "source in this tree implements. */\n.section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        print(f"[{name}] {len(traps)} export slot(s) trapped: "
              + ", ".join(f"{o}:{n}" for o, n in traps))
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name, "def": str(mod["def"]),
         "trapped": [{"ordinal": o, "name": n} for o, n in traps]}, indent=1) + "\n")

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    compile_one(pad, pad_obj, incs, defines, flags)

    entry_obj = write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)
    # One thunk per import slot, in IAT order: the thunk jumps through the PE2
    # slot, which the loader overwrites with that provider's export address.
    thunks = [THUNK_STUB]
    for sym, _, _ in imports:
        thunks.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                      f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunks.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{name}_thunks.S", "".join(thunks))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + extra
    print(f"[{name}] import blocks: "
          + ", ".join(f"{k}:{len(v)}" for k, v in blocks))

    # -- pass 1: measure .text (IAT slots are ABS symbols, not yet defined) --
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] \
        + [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")

    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slot(s) from {len(blocks)} provider(s), "
          f"ends {iat_start + 4 * len(imports):#x})")

    # -- final link: IAT slots are absolute symbols at CODE_BASE+iat_start ---
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    # -- export directory: every .def line -> its symbol's code offset -------
    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        if exp in defined:
            entry = symbols.get(exp)
            if entry is None:
                raise SystemExit(f"[{name}] export {ordinal} {exp}: defined but "
                                 f"absent from the linked ELF")
            target = entry[0] - CODE_BASE
        else:
            target = symbols[exp][0] - CODE_BASE if exp in symbols else None
            if target is None:
                raise SystemExit(f"[{name}] export {ordinal} {exp}: trap stub "
                                 f"missing from the linked ELF")
            target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} at code+{target:#x} "
                             f"outside the code region [0,{iat_start:#x})")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")

    # -- pack: PE2 image with N provider blocks, then make it a DLL ----------
    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                     mod["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, mod["uid2"], mod["uid3"]))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / mod["out"]
    out.write_bytes(blob)
    print(f"[{name}] exports={len(targets)} dir at code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this provider (repeatable; default all)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report unresolved symbols only")
    args = ap.parse_args()

    modules = args.module or ["hal", "sg", "wsgraphicdrawer"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    built = []
    for name in modules:
        out = build_module(name, MODULES[name], args.compile_only)
        if out:
            r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
            if r.returncode:
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK")
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
