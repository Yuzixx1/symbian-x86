#!/usr/bin/env python3
"""build_aknpictograph.py -- build the GENUINE AKNPICTOGRAPH.DLL as a PE2 E32.

Source is the unmodified upstream file named by the real MMP in
upstream-symbian/oss.FCL.sf.mw.uiresources/pictographs/AknPictograph
(read-only, never written):

  group/AknPictograph.mmp   TARGET AknPictograph.dll, TARGETTYPE dll,
                            UID 0x1000008D 0x10207364,
                            SOURCEPATH ../src,
                            SOURCE AknPictographInterface.cpp (the only source),
                            LIBRARY EUSER.LIB FEATMGR.LIB,
                            DEFFILE ../EABI -> EABI/AknPictographU.DEF
      -> AKNPICTOGRAPH.DLL   the pictograph *interface* DLL that S60 5th
                            edition AvKon apps import: one genuine export,
                            CAknPictographInterface::NewL(CCoeControl&,
                            MAknPictographAnimatorCallBack&) at ordinal 1
                            (_ZN23CAknPictographInterface4NewLER11CCoeControlR30MAknPictographAnimatorCallBack).

This is a thin loader by design, and the build keeps it that way: NewL asks
FEATMGR whether pictographs are supported and, when they are, loads the
polymorphic AknPictographImpl.dll from z:\\sys\\bin and calls its ordinal 1
factory (EABI/AknPictographImplU.DEF).  Both of those call sites are the
genuine upstream code; nothing is reimplemented here.

Conventions are the proven genuine-source pipeline (tools/genuine_build.py
compile flags/defines and .def parser, a generated casefold include tree,
positional genuine EABI export table, PE2 packing with one import block per
provider via genuine/pack_multi.py, tools/e32read.py validation):

  * EUSER imports are real PE2 import slots bound from the genuine
    kernelhwsrv/kernel/eka/bx86gcc/euseru.def ordinals (EUSER.DLL is a
    prebuilt resident image, so it is bound without a residency check --
    the genuine/eikalert and genuine/aknskinsrv recipe).
  * FEATMGR imports are bound the same way from the genuine
    upstream-symbian/oss.FCL.sf.os.persistentdata/featuremgmt/featuremgr/
    eabi/featmgru.def ordinals, but ONLY when a genuine FEATMGR.DLL is
    resident in genuine/build/ (the port-wide provider convention).  No
    genuine FEATMGR image exists in this workspace yet, so the three
    FeatureManager calls fall back to zero-returning port stubs generated
    into imports/aknpictograph_stubs.S and recorded in
    obj/aknpictograph_stubs.json.  Consequence, stated plainly: with the
    fallback in effect FeatureSupported() reports EFalse, NewL returns NULL
    and no pictograph is ever drawn.  That is a fail-closed "feature absent"
    answer -- never invented pictograph data and never a faked export.  The
    remedy is a genuine FEATMGR.DLL in genuine/build/ (see README.md).

Port glue is confined to genuine/aknpictograph/ and consists of exactly two
things: the generated stub file for the FEATMGR imports above, and
imports/port_shims.cpp (operator delete, because the genuine EUSER.DLL exports
none; allocation already goes through the genuine User::AllocZL import) plus
imports/inc/{aknpictograph_prefix.h,bldvariant.hrh} for the variant feature id.
The single export is the genuine compiled function: an export that had no
source stops the build, failed closed, rather than being filled with a stub.

Usage (from qemu-port/):
  python3 genuine/aknpictograph/build_aknpictograph.py
  python3 genuine/aknpictograph/build_aknpictograph.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent        # qemu-port/genuine/aknpictograph
PORT = HERE.parent.parent                     # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
PICTO = UIRES / "pictographs" / "AknPictograph"
PICTO_API = UIRES / "uiresources_pub" / "pictograph_api" / "inc"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
FEATMGR = PDATA / "featuremgmt" / "featuremgr"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
SCREENDRIVER = GRAPH / "graphicsdeviceinterface" / "screendriver"
WSERV = GRAPH / "windowing" / "windowserver"
STORE = PDATA / "persistentstorage" / "store"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (variant/qemu_variant.h)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree ---------------------------------------------------
# Linux g++ include lookup is case-sensitive while the genuine sources spell
# Epoc32 headers in their original mixed case (<gdi.h> for GDI.H,
# <s32std.h> for S32STD.H, ...), so the tree carries every spelling by
# aliasing the real headers, plus the component subdirectories the
# <graphics/gdi/...>-style includes use.
CASEFOLD_DIRS = {
    "": [PICTO_API, FEATMGR / "inc", STORE / "INC",
         KH / "userlibandfileserver" / "fileserver" / "inc",
         GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
         WSERV / "inc", WSERV / "inc" / "Graphics",
         # openfont.h / fntstore.h and the Graphics/-prefixed copies live in
         # the gdi chunk's generated tree (read-only reuse, same as
         # genuine/eikalert and genuine/aknskinsrv)
         PORT / "genuine" / "gdi" / "inc",
         IMPORTS / "inc"],
    "graphics": [GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc", WSERV / "inc",
                 WSERV / "inc" / "Graphics", IMPORTS / "inc"],
    "graphics/gdi": [GDI / "inc"],
    "Graphics/gdi": [GDI / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "graphics/fbs": [FBS / "inc"],
}

INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[>"]')

# --- module, one per MMP -----------------------------------------------------
MODULES = {
    # pictographs/AknPictograph/group/AknPictograph.mmp
    "aknpictograph": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x10207364,
        "def": PICTO / "EABI" / "AknPictographU.DEF",
        "sources": [PICTO / "src" / "AknPictographInterface.cpp"],
        # This chunk's only port glue (operator delete pairing the EUSER
        # allocator, plus the export-trap target); see imports/port_shims.cpp.
        "glue": [IMPORTS / "port_shims.cpp"],
        # -include: the device build provides epoc32/include/bldvariant.hrh
        # (the variant feature ids); this workspace does not, so the port
        # substitute in imports/inc/ supplies KFeatureIdJapanesePicto.
        "prefix": "aknpictograph_prefix.h",
        "incs": [PICTO / "src", PICTO / "inc", PICTO_API,
                 FEATMGR / "inc", UIRES / "inc"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  A provider's import block is bound from
# its genuine EABI .def ordinal order; an import resolves to a provider only
# when the provider's genuine image is resident in genuine/build/ (EUSER is the
# prebuilt resident image and is always bound).
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("featmgr", FEATMGR / "eabi" / "featmgru.def"),
]
ALWAYS_RESIDENT = {"euser"}

DLL_ENTRY_STUB = """\
/* Generated by build_aknpictograph.py: DLL entry stub.  An E32 DLL has no
   process entry point and this one needs none (it exports NewL and nothing
   runs at load time); the E32 header's entry offset must still point at
   valid code, so it points here. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_HEADER = """\
/* Generated by build_aknpictograph.py: PE2 import thunks (one per import
   slot).  Each thunk is called normally (R_386_PC32) and jumps through its
   IAT slot (R_386_32 against an SHN_ABS symbol), which the kernel loader
   overwrites with the provider's real export address. */
.section .text
"""


# --- shell helpers -----------------------------------------------------------
def run(*args):
    # The harness exports LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus/as; strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def compile_one(src, obj, incs, defines, flags):
    if src.suffix in (".S", ".s"):
        cmd = ["gcc", "-m32", "-c", str(src), "-o", str(obj)]
    else:
        cmd = [gb.compiler_for(src)] + flags
        cmd += [f"-I{i}" for i in incs if i]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")
    return obj


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def nm_set(*args):
    r = run("nm", *args)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def elf_symbols(blob):
    """Minimal ELF32-i386 symbol table reader: {name: (value, shndx)}."""
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:
                       sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, info, _, shndx = \
                struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                               "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def text_end(elf):
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def build_include_tree(sources):
    """Recreate the epoc32/include layout as an exact-case + alias symlink
    tree, then add an alias for every #include spelling the sources use."""
    (IMPORTS / "inc").mkdir(parents=True, exist_ok=True)
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if srcdir.is_dir():
                files += [f for f in srcdir.iterdir() if f.is_file()]
        for f in files:
            for alias in (f.name, f.name.lower(), f.name.upper(),
                          f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix,
                          f.stem.upper() + f.suffix.upper(),
                          f.stem[0].lower() + f.stem[1:] + f.suffix,
                          f.stem[0].upper() + f.stem[1:] + f.suffix):
                link = d / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())
        byfold = {}
        for f in files:
            if (d / f.name).is_file() or (d / f.name).is_symlink():
                byfold.setdefault(f.name.lower(), d / f.name)
        scan = list(files) + [s for s in sources if s.exists()]
        for f in scan:
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            for m in INCLUDE_RE.finditer(text):
                inc = m.group(1)
                if "/" in inc or (d / inc).exists():
                    continue
                link = byfold.get(inc.lower())
                if link is not None:
                    alias = d / inc
                    if not alias.exists() and not alias.is_symlink():
                        alias.symlink_to(link.resolve())


def provider_exports(name):
    """[(key, {mangled name: 1-based ordinal})] for every bindable provider.

    A provider is bindable when its genuine EABI .def exists in the workspace
    AND (it is always-resident, i.e. EUSER) or its genuine image is resident in
    genuine/build/.  Anything else falls through to the port stubs."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        if key not in ALWAYS_RESIDENT and \
                not (OUT / f"{key.upper()}.DLL").exists():
            print(f"warning: provider {key} not resident in {OUT} "
                  f"(no {key.upper()}.DLL): its imports become port stubs")
            continue
        if key == name:
            continue
        tables.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return tables


def stub_body(module, symbols):
    body = [f"/* Generated by build_aknpictograph.py: zero-returning port "
            f"stubs for {module}.  These are genuine *imports* of the upstream "
            f"source whose provider image does not exist in this workspace "
            f"yet (FEATMGR.DLL -- see README.md), never exports and never "
            f"pictograph data.  Manifest: obj/{module}_stubs.json. */\n"
            f".section .text\n"]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def build_module(name, mod, compile_only=False):
    incs = [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
           [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES)
    flags = list(gb.COMPILE_FLAGS)
    if mod.get("prefix"):
        flags += ["-include", str(IMPORTS / "inc" / mod["prefix"])]
    for src in mod["sources"] + mod.get("glue", []):
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")
    objs = []
    for i, src in enumerate(mod["sources"] + mod.get("glue", [])):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, defines, flags))

    undef = nm_set("-u", *[str(o) for o in objs]) - \
        nm_set("--defined-only", *[str(o) for o in objs]) - {"__divdi3"}
    providers = provider_exports(name)
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, stubs = [], []
    for sym in sorted(undef):
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], 999), i[0]))
    if len({p for _, p, _ in imports}) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[{name}] more than K_MAX_IMPORT_DLLS="
                         f"{K_MAX_IMPORT_DLLS} provider blocks")
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    for s in stubs:
        print(f"    stub {s}")
    (OBJ / f"{name}_unknown.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")
    if compile_only:
        return None
    return link_and_pack(name, mod, objs, imports, stubs)


def link_and_pack(name, mod, objs, imports, stubs):
    # -- exports --------------------------------------------------------------
    # Every .def entry must come from compiled genuine source.  This chunk has
    # no trap policy on purpose: a slot this toolchain cannot emit stops the
    # build instead of being filled with a stub that would look genuine.
    exports = gb.parse_def(mod["def"])
    defined = nm_set("--defined-only", *[str(o) for o in objs])
    missing = [(ordinal, exp) for ordinal, exp in exports
               if exp not in defined]
    if missing:
        raise SystemExit(f"[{name}] .def exports with no source (refusing to "
                         f"emit a stub export): {missing}")
    extra_objs = []

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{name}] export pad asm failed")
    extra_objs.append(pad_obj)

    if stubs:
        stubs_file = IMPORTS / f"{name}_stubs.S"
        stubs_file.write_text(stub_body(name, sorted(stubs)))
        extra_objs.append(write_asm(stubs_file, stubs_file.read_text()))
    elif (IMPORTS / f"{name}_stubs.S").exists():
        (IMPORTS / f"{name}_stubs.S").unlink()   # stale from an earlier build
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")

    entry_obj = write_asm(OBJ / f"{name}_entry.S", DLL_ENTRY_STUB)

    thunks = OBJ / f"{name}_thunks.S"
    body = [THUNK_HEADER]
    for sym, _, _ in imports:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(thunks, "".join(body))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    script = HERE / "link_dll_aknpictograph.ld"
    all_objs = [entry_obj] + objs + [thunk_obj] + extra_objs

    # -- pass 1: measure .text (IAT slot symbols are ABS, not yet defined) ----
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots from {len(blocks)} provider(s))")

    # -- final link -----------------------------------------------------------
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        if exp not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF "
                             f"symbol missing from final link")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
        targets.append(target)

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                     mod["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, mod["uid2"],
                                  mod["uid3"]))
    flags_v, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags_v | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    # No epocstacksize/epocheapsize in AknPictograph.mmp: keep the E32
    # defaults (4096 / 1048576 / 8192), exactly as pack_multi stamps them.
    print(f"[{name}] imports={len(imports)} exports={len(targets)} "
          f"iat={iat_start:#x}")
    for sym, provider, ordinal in imports:
        print(f"  import {symbols[sym][0] - CODE_BASE:#06x} {provider} "
              f"@{ordinal} {sym}")
    for ordinal, exp in exports:
        print(f"  export ord {ordinal} {exp}")
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default all)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    modules = args.module or ["aknpictograph"]
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    all_sources = [s for m in MODULES.values()
                   for s in m["sources"] + m.get("glue", [])]
    build_include_tree(all_sources)

    built, failed = [], []
    for name in modules:
        try:
            out = build_module(name, MODULES[name], args.compile_only)
        except SystemExit as exc:
            print(f"[{name}] FAILED: {exc}", file=sys.stderr)
            failed.append(name)
            continue
        if out:
            if run(sys.executable, TOOLS / "e32read.py", out,
                   "--quiet").returncode:
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK")
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")
    if failed:
        raise SystemExit(f"failed modules: {failed}")


if __name__ == "__main__":
    main()
