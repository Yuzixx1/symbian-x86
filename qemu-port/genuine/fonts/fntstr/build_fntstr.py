#!/usr/bin/env python3
"""build_fntstr.py -- build the GENUINE font store (FNTSTR.DLL) as PE2 E32.

Sources are the unmodified upstream files named by the real MMP in
upstream-symbian/oss.FCL.sf.os.textandloc (read-only, never written):

  fontservices/fontstore/group/FNTSTORE.MMP
      target fntstr.dll, UID 0x1000008D/0x10003B1A, sourcepath ../src
      -> genuine/build/FNTSTR.DLL

This is the real CFontStore/COpenFont/CBitmapFont engine that replaces the
link-only fntstore stub compiled into the current FBSERV/GDI images
(genuine/fbs/imports/fntstore_stub.cpp, genuine/gdi/imports/fntstore_stub.cpp):
no fonts are loaded and Rasterize() returns EFalse there, while this DLL ships
the genuine FNTSTORE.CPP (5116 lines), OPENFONT.CPP, FNTBODY.CPP, FNTUTIL.CPP,
ShaperCache.CPP, linkedfonts.cpp and patchableconstants.cpp.  Wiring it in as a
provider for FBSERV/GDI is the fbs/gdi owners' change -- see README.md here.

Conventions (compile flags, define set, include roots, link script, parse_def,
CODE_BASE, two-pass exports+imports link, PE2 packing) come from
tools/genuine_build.py, genuine/fbs/build_fbs.py and genuine/gdi/build_gdi.py;
PE2 packing with N provider blocks is genuine/pack_multi.py.

Libraries the MMP links that this tree does not ship as genuine DLLs (ecom,
and the port's missing allocation/TLS/entry glue) are supplied as link-only
stubs under genuine/fonts/fntstr/imports/ -- ONLY here, never in other
components' trees.  Imports that a genuine provider in this tree does export
(euser, efsrv, gdi, bitgdi, fbscli, and stream/store symbols from ESTOR.DLL)
are real PE2 import slots; the retired `s32*.h` substitutes and `estor_stub.cpp`
are gone.  The store's genuine INC headers are casefolded into `inc/` by
`build_include_tree`, and `link_dll_fntstr.ld` discards `.init_array` the genuine
sources emit (the port runs no static initialisers).

Usage (from qemu-port/):
  python3 genuine/fonts/fntstr/build_fntstr.py
  python3 genuine/fonts/fntstr/build_fntstr.py --compile-only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/fonts/fntstr
PORT = HERE.parent.parent.parent                # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" / "fontservices" / "fontstore"
UPGFX = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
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

GDI = UPGFX / "graphicsdeviceinterface" / "gdi"
BITGDI = UPGFX / "graphicsdeviceinterface" / "bitgdi"
FBS = UPGFX / "fbs" / "fontandbitmapserver"
COMMONGFX = UPGFX / "graphicsutils" / "commongraphicsheaders" / "inc"
# The genuine stream store's own headers (s32file.h/s32std.h/...): the store
# sources spell them UPPERCASE (S32FILE.H) while FNTSTORE.CPP includes them with
# lowercase angle brackets.  Casefold them into INC_GEN alongside the other
# include roots (same mapping genuine/estor/build_estor.py uses).
STORE_INC = (REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
             / "persistentstorage" / "store" / "INC")

# --- casefold include tree -------------------------------------------------
# The genuine sources spell includes case-insensitively (<FNTSTD.H>,
# <graphics/shapeimpl.h> for gdi/inc/ShapeImpl.h, <hextree.h> for
# gdi/inc/hextree.h) exactly as genuine/gdi/build_gdi.py handles; the
# epoc32/include layout is reconstructed as a symlink tree (generated, never
# committed).  The component's own headers (FNTSTORE.H, OPENFONT.H, ...) come
# from fontstore/inc -- the GENUINE ones, not a substitute.
CASEFOLD_DIRS = {
    "": [UP / "inc", UP / "src", UP / "traces",
         GDI / "inc", GDI / "lookuptable", FBS / "inc", BITGDI / "inc",
         COMMONGFX, EKA / "include",
         KH / "halservices" / "hal" / "inc",
         KH / "userlibandfileserver" / "fileserver" / "inc",
         STORE_INC, IMPORTS / "inc"],
    "graphics": [GDI / "inc", FBS / "inc", UP / "inc", COMMONGFX,
                 IMPORTS / "inc"],
    "graphics/gdi": [GDI / "inc"],
    "ecom": [IMPORTS / "inc" / "ecom"],
}

MODULES = {
    # fontservices/fontstore/group/FNTSTORE.MMP
    "fntstr": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x10003B1A,
        "def": UP / "eabi" / "fntstr2U.def",
        "rtti": False,          # no libsupc++ in the port: typeinfo is trapped
        "srcsets": [
            (UP / "src", ["FNTBODY.CPP", "FNTSTORE.CPP", "FNTUTIL.CPP",
                          "OPENFONT.CPP", "ShaperCache.CPP", "linkedfonts.cpp",
                          "patchableconstants.cpp"]),
        ],
        # FNTSTORE.MMP: MACRO KMaxGlyphCacheMemory=32768
        "defines": ["KMaxGlyphCacheMemory=32768"],
        "incs": [UP / "inc", UP / "traces", GDI / "inc", FBS / "inc", COMMONGFX,
                 # the genuine stream store's own headers (s32*.h)
                 STORE_INC],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  Each entry maps a provider key to the
# genuine .def whose ordinal order that provider's export directory uses; the
# landed N-DLL loader binds a slot from the provider its import block names.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    # the genuine stream store: stream/store symbols bind ESTOR.DLL ordinals
    ("estor", REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
     / "persistentstorage" / "store" / "eabi" / "estor3.def"),
]

# Genuine export slots with no implementing source in this build.  Keeping the
# slot (trapped) is what preserves every later ordinal: with -fno-rtti the
# typeinfo/vtable objects the .def lists are emitted by RVCT but not by this
# toolchain where no key function exists.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI", "_ZTS",               # typeinfo objects
    "_ZTV",                       # vtables
    "_ZN11CBitmapFont4NewLE",     # ABSENT in fntstr2U.def itself
    "_ZNK20CLinkedTypefaceGroup21AntiAliasingThresholdEv",   # ABSENT
    "_ZNK20TOpenFontCharMetrics18BaselineCorrectionEv",      # ABSENT
    # fntstr2U.def drift: these names are an older linked-typeface API
    # (CLinkedTypefaceElement, TLinkedTypefaceSpecArgs, AddTypeface(TDesC...)
    # and friends) that the CURRENT fontstore sources no longer define -- the
    # sources carry CLinkedTypefaceElementSpec / TLinkedTypefaceSpecificationArgs
    # instead (e.g. FNTSTORE.CPP:4437 defines
    # CreateLinkedTypeface(const TLinkedTypefaceSpecificationArgs&,...) whose
    # gcc mangling differs from the def's stale one).  The def even lists a
    # literal `_ZNPlaceholderAbsent` @169.  Trapping keeps every later ordinal
    # positionally correct; calling one panics with its .def ordinal.
    "_ZN22CLinkedTypefaceElement",
    "_ZNK22CLinkedTypefaceElement",
    "_ZN10CFontStore16RemoveLinkedFont",
    "_ZN10CFontStore20CreateLinkedTypefaceERK23",
    "_ZN10CFontStore30IsValidLinkedFontSpecificationEi",
    "_ZN28CLinkedTypefaceSpecification11AddTypefaceERK7TDesC16",
    "_ZN28CLinkedTypefaceSpecification4NewLERK7TDesC16",
    "_ZNK28CLinkedTypefaceSpecification17NumberOfTypefacesEv",
    "_ZNK28CLinkedTypefaceSpecification8TypeFaceEi",
    "_ZNK11CBitmapFont12IsLinkedFontEv",
    "_ZNK11CBitmapFont17FontWithCharacter",
    "_ZNK11CBitmapFont19NextFontClientSpaceEv",
    "_ZNK11CBitmapFont21LinkedFontInformationEv",
    "_ZNPlaceholderAbsent",
    "_ZN20CLinkedTypefaceGroup24SetAntiAliasingThresholdEi",
    "_ZN20TOpenFontCharMetrics21SetBaselineCorrectionEi",
)


def trappable(symbol):
    return symbol.startswith(NO_SOURCE_TRAP_PREFIXES)


def euser_ordinals():
    """name -> 1-based EUSER ordinal, from the genuine EABI/gcc def."""
    defs = {}
    for line in (EKA / "bx86gcc" / "euseru.def").read_text(
            encoding="utf-8", errors="ignore").splitlines():
        line = line.split(";", 1)[0].strip()
        if not line:
            continue
        name, _, rest = line.partition("@")
        name = name.strip()
        if not name or not rest.strip():
            continue
        digits = "".join(ch for ch in rest.strip() if ch.isdigit())
        if digits:
            defs[name] = int(digits)
    return defs


def provider_exports():
    """[(key, {mangled name: 1-based ordinal})] minus EUSER (parsed separately)."""
    out = []
    for key, deff in PROVIDER_DEFS:
        if key == "euser":
            continue
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        out.append((key, {name: ordinal for ordinal, name in gb.parse_def(deff)}))
    return out


# --- shell helpers ---------------------------------------------------------
def run(*args, **kw):
    # The harness exports LD_LIBRARY_PATH pointing at its own libstdc++, which
    # breaks the host cc1plus; strip it for children.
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
                continue
            for f in srcdir.iterdir():
                if not f.is_file():
                    continue
                for alias in (f.name.lower(), f.stem + f.suffix.lower()):
                    link = d / alias
                    # A retired substitute header leaves a dangling alias in
                    # this generated tree; repair it so the genuine store
                    # header can claim the lowercase spelling again.
                    if link.is_symlink() and not link.exists():
                        link.unlink()
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())


def compiler_for(src):
    if src.suffix.upper() in (".CPP", ".CC", ".CXX", ".C"):
        return "g++"
    return gb.compiler_for(src)


def compile_flags(mod):
    flags = list(gb.COMPILE_FLAGS)
    if mod.get("rtti"):
        flags = [f for f in flags if f != "-fno-rtti"] + ["-frtti"]
    return flags


def compile_one(src, obj, incs, defines, flags):
    if src.suffix in (".S", ".s"):
        r = run("gcc", "-m32", "-c", str(src), "-o", str(obj))
    else:
        cmd = [compiler_for(src)] + flags
        cmd += [f"-I{i}" for i in incs]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
        r = run(*cmd)
    if r.returncode:
        raise SystemExit(f"compile failed: {src}")


def defined_symbols(objs):
    r = run("nm", "--defined-only", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def undefined_in(objs):
    r = run("nm", "-u", *objs)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def elf_symbols(blob):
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
            name_off, value, _, info, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def text_end(elf):
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40) for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


ENTRY_STUB = """
/* Generated by build_fntstr.py: image entry stub.  A DLL's real work is done
   on demand from its exported functions. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_fntstr.py: PE2 import thunks (one per import slot). */
.section .text
"""


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    r = run("gcc", "-m32", "-c", str(path), "-o", str(obj))
    if r.returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


SRC_VIEW = HERE / "src"          # generated source view (symlinks + patches)
PATCHED = HERE / "patched"       # files that replace their upstream original


def upstream_files(d):
    return sorted(f for f in d.iterdir() if f.is_file())


def source_view(upstream_dir):
    """Symlink view of an upstream source directory, with patched files on top.

    qemu-port never writes to upstream-symbian/ (read-only source to compile
    FROM), but a corrected copy under patched/ can shadow the original
    *including for quoted includes*, because gcc resolves "..." relative to the
    path it opened.  (Same mechanism as genuine/fbs/build_fbs.py.)
    """
    view = SRC_VIEW / upstream_dir.name
    view.mkdir(parents=True, exist_ok=True)
    for f in upstream_files(upstream_dir):
        link = view / f.name
        if not link.is_symlink() and not link.exists():
            link.symlink_to(f.resolve())
    for f in sorted(PATCHED.iterdir()):
        if not f.is_file():
            continue
        link = view / f.name
        if link.is_symlink():
            link.unlink()
        link.write_bytes(f.read_bytes())
    return view


def view_sources(name, mod):
    """Sources of a module, with its srcset directories mapped into the view."""
    sources = []
    for base, names in mod["srcsets"]:
        view = source_view(base)
        sources += [view / n for n in names]
    return sources


def module_sources(name, mod):
    sources = view_sources(name, mod)
    sources += sorted(IMPORTS.glob("*.cpp"))
    return sources


def build_module(name, mod, euser, compile_only=False):
    incs = [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
           [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    flags = compile_flags(mod)
    sources = module_sources(name, mod)
    for src in sources:
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines, flags)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs) - {"__divdi3"}
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in euser:
            imports.append((sym, "euser", euser[sym]))
            continue
        for key, table in providers:
            if key != name and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    globals()[f"_UNKNOWN_{name}"] = unknown
    imports.sort(key=lambda i: (order[i[1]], i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"other={len(unknown)}")
    for s in unknown:
        print(f"    {s}")
    if compile_only:
        return None
    if unknown:
        raise SystemExit(f"[{name}] unresolved symbols with no provider: "
                         f"{unknown[:8]}")
    return link_and_pack(name, mod, objs, imports, incs, defines, flags)


def link_and_pack(name, mod, objs, imports, incs, defines, flags):
    # -- exports ---------------------------------------------------------------
    exports = gb.parse_def(mod["def"])
    mapping = dict(mod.get("export_map", {}))
    defined = defined_symbols(objs)
    traps, fatal = [], []
    for ordinal, exp in exports:
        if mapping.get(exp, exp) in defined:
            continue
        (traps if trappable(exp) else fatal).append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:6]}")
    extra_objs = []
    if traps:
        body = ["/* Generated by build_fntstr.py: unimplemented genuine export "
                "slots. */\n.section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        print(f"[{name}] {len(traps)} export slots trapped (no source in tree)")
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name, "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
        indent=1) + "\n")

    if exports:
        pad = OBJ / f"{name}_export_pad.s"
        pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                       ".global _genuine_export_base\n_genuine_export_base:\n"
                       f".space {4 * len(exports)}\n")
        pad_obj = OBJ / f"{name}_export_pad.o"
        compile_one(pad, pad_obj, incs, defines, flags)
        extra_objs.append(pad_obj)

    # A DLL has no process entry point: a `ret` stub so the E32 header's entry
    # offset points at valid code.
    entry_objs = [write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)]
    # One thunk per import slot, in IAT order: the thunk jumps through the PE2
    # slot the loader overwrites with the provider's export address.
    thunks = OBJ / f"{name}_thunks.S"
    body = [THUNK_STUB]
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

    # Local copy of ../link_dll.ld that discards .init_array/.ctors: the genuine
    # font-store sources emit static initialisers, which the port cannot run and
    # which would otherwise become an allocated section pack_multi rejects.
    script = HERE / "link_dll_fntstr.ld"
    all_objs = entry_objs + objs + [thunk_obj] + extra_objs

    # -- pass 1: measure .text (IAT slot symbols are ABS, not yet defined) ----
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] \
        + [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots from {len(blocks)} provider(s))")

    # -- final link ----------------------------------------------------------
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4*k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        sym = mapping.get(exp, exp)
        if sym not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF symbol "
                             f"{sym!r} missing; add it to the module export_map")
        target = symbols[sym][0] - CODE_BASE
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
    struct.pack_into("<3i", blob, 56, mod.get("heap_min", 4096),
                     mod.get("heap_max", 1048576), mod.get("stack", 8192))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{name}] imports={len(imports)} exports={len(targets)} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default all)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report undefined symbols only")
    args = ap.parse_args()

    modules = args.module or ["fntstr"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    euser = euser_ordinals()
    built, failed = [], []
    for name in modules:
        try:
            out = build_module(name, MODULES[name], euser, args.compile_only)
        except SystemExit as exc:
            print(f"[{name}] FAILED: {exc}", file=sys.stderr)
            failed.append(name)
            continue
        if out:
            r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
            if r.returncode:
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK")
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")
    if failed:
        raise SystemExit(f"failed modules: {failed}")


if __name__ == "__main__":
    main()
