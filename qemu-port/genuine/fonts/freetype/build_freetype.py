#!/usr/bin/env python3
"""build_freetype.py -- build the GENUINE FreeType font rasterizer plugin
(FREETYPE.DLL, targettype PLUGIN) as a PE2 E32 image.

Sources are the unmodified files named by the real MMP (read-only, never
written):

  oss.FCL.sf.os.textandloc/fontservices/freetypefontrasteriser/group/FREETYPE.MMP
      target freetype.dll, targettype PLUGIN, UID 0x10009D8D 0x100012A7,
      source ../src/FTRAST2.CPP (the COpenFontRasterizer wrapper, with its
      ECOM ImplementationGroupProxy) plus the bundled FreeType 2.2.1 C
      sources (base/truetype/cff/pshinter/smooth/sfnt/raster/autofit).

  Exports come from eabi/ftU.def: 13 positional slots -- with ordinal 1
  rebound to ImplementationGroupProxy(TInt&) (see ECOM_ORD1_PROXY below),
  the CFreeTypeRasterizer typeinfo/vtable at 7/13, the internal typeinfo/
  vtable slots marked ABSENT upstream, kept as null slots so no ordinal
  shifts.

Conventions (compile flags, define set, include roots, link script, parse_def,
CODE_BASE, two-pass IAT link, PE2 packing, export-directory patch) come from
tools/genuine_build.py, genuine/gdi/build_gdi.py and genuine/fbs/build_fbs.py;
PE2 packing with N provider blocks is genuine/pack_multi.py.

Libraries the MMP names that have no genuine DLL staged in this port
(fntstr, charconv, estlib, ecom client, gdi client) are link-only stubs under
genuine/fonts/freetype/imports/ -- ONLY here, never in another component's
tree. euser is a real PE2 provider block (bx86gcc/euseru.def ordinals, bound
against the staged genuine EUSER).

Usage (from qemu-port/):
  python3 genuine/fonts/freetype/build_freetype.py
  python3 genuine/fonts/freetype/build_freetype.py --compile-only
"""

import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent        # qemu-port/genuine/fonts/freetype
PORT = HERE.parent.parent.parent              # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

TEXTANDLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
FT = TEXTANDLOC / "fontservices" / "freetypefontrasteriser"
FONTSTORE = TEXTANDLOC / "fontservices" / "fontstore"
UPGFX = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402 (flags/defines/link scripts)
import pack_multi                     # noqa: E402 (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser, KDynamicLibraryUidValue,
    KImageDll)

INC_GEN = HERE / "inc"          # generated casefold include tree (symlinks)

# ELF image layout constants: code links at 0x400000 (KImageCodeBase...), the
# same value every genuine x86 build in this port uses.
CODE_BASE = 0x400000
IAT_ALIGN = 16
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

GDI = UPGFX / "graphicsdeviceinterface" / "gdi"
PLUGFW = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" / \
    "lowlevellibsandfws" / "pluginfw"

MMP = FT / "group" / "FREETYPE.MMP"
DEF_FILE = FT / "eabi" / "ftU.def"
FT2 = FT / "freetype2"

NAME = "freetype"
UID2 = 0x10009D8D          # targettype PLUGIN: polymorphic interface DLL
UID3 = 0x100012A7

IAT_ALIGN = 16

# epoc32-style include layout reconstructed as a generated symlink tree (the
# same approach build_gdi.py / build_fntstr.py use): <graphics/...> and
# <ecom/...> spellings, plus owned substitutes under imports/ (sys/, charconv).
CASEFOLD_DIRS = {
    "": [
        FT2 / "include",
        FT2 / "src",
        FONTSTORE / "inc",
        GDI / "inc",
        EKA / "include",
        KH / "userlibandfileserver" / "fileserver" / "inc",
        IMPORTS / "inc",
    ],
    "graphics": [FONTSTORE / "inc", GDI / "inc"],
    "graphics/gdi": [GDI / "inc"],
    "ecom": [PLUGFW / "Framework" / "inc"],
    "sys": [IMPORTS / "inc" / "sys"],
}

# euser is the only staged genuine provider; everything else the MMP names
# (fntstr, efsrv, estlib, charconv, ecom, gdi) resolves to link-only stubs
# under imports/.
PROVIDER_DEFS = [
    # (key, def file) -- resolution order; keys name the PE2 import blocks and
    # the DLL names the loader binds. All four have genuine DLLs staged (or
    # landing) in build/: EUSER (staged), EFSRV (staged), GDI.DLL (staged),
    # ECOM.DLL (staged), FNTSTR (landing in parallel in genuine/fonts/fntstr).
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" /
     "efsrvu.def"),
    ("fntstr", TEXTANDLOC / "fontservices" / "fontstore" / "eabi" /
     "fntstr2U.def"),
    ("ecom", PLUGFW / "Framework" / "eabi" / "EComu.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
]

# _ZTI19CFreeTypeRasterizer (ord 7) cannot be emitted: this build is
# -fno-rtti (no libstdc++ in the port), so the typeinfo object does not
# exist. The slot keeps its position and traps, like the _ZTI slots of the
# gdi/fntstr builds. The vtable slot (13) is real.
TRAP_EXPORTS = {"_ZTI19CFreeTypeRasterizer"}

# Ordinal 1 is the ECOM plugin contract, not ftU.def's NewL: ECOM loads the
# plugin and takes RLibrary::Lookup(1) as ImplementationGroupProxy(TInt&)
# (pluginfw Framework/frame/UnloadPolicy.cpp:88 KImplementationGroupProxy =
# 1, :94/:108), then CLoadManager::GetNewLPointerAndProxyTableRowL
# (loadmanager.inl:38-60) calls that pointer and scans the returned table for
# the implementation UID. Every TARGETTYPE PLUGIN in this port binds ordinal
# 1 to this symbol (genuine/avkon/build_akninit.py:94-96). NewL stays in the
# image un-exported, reached only through the proxy table row. Shared with
# tools/r1_genuine_freetype_test.py, whose export gate expects the same
# symbol here.
KECOM_PROXY_EXPORT = "_Z24ImplementationGroupProxyRi"


# ftU.def line: <name> @ <ord> [NONAME] [ABSENT] [; comment]. ABSENT keeps
# the ordinal position but exports nothing (the genuine ARM image leaves
# those export-directory slots empty).
FT_DEF_LINE_RE = re.compile(
    r"^(?P<name>.+?)\s+@\s*(?P<ord>\d+)\s*(?P<kw>[A-Za-z0-9_ ]*)$")


def parse_ft_def(path):
    """[(ordinal, name, absent_bool)] in ordinal order from eabi/ftU.def."""
    entries = []
    in_exports = False
    for lineno, line in enumerate(
            path.read_text(errors="replace").splitlines(), 1):
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        if code.upper() == "EXPORTS":
            in_exports = True
            continue
        m = FT_DEF_LINE_RE.match(code)
        if not m:
            raise SystemExit(f"{path}:{lineno}: unparseable export line "
                             f"{code!r}")
        entries.append((int(m.group("ord")), m.group("name"),
                        "ABSENT" in m.group("kw").upper().split()))
    entries.sort(key=lambda e: e[0])
    return entries


def run(*args, **kw):
    # The harness exports LD_LIBRARY_PATH pointing at its own libstdc++, which
    # breaks the host g++ (see build_gdi.py); strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True,
                       text=True, env=env, **kw)
    if r.returncode:
        sys.stderr.write((r.stdout or "") + (r.stderr or ""))
    return r


def mmp_sources(mmp):
    """Parse FREETYPE.MMP source lines -> resolved source paths.

    Paths are relative to the current SOURCEPATH (default: the MMP's group/
    directory); a leading '/' means mmp-directory-relative. Resource blocks
    (start resource ... end) and comments are skipped. The MMP is read-only.
    """
    mmp_dir = mmp.parent
    sources = []
    sourcepath = mmp_dir
    in_block = False
    for raw in mmp.read_text(errors="replace").splitlines():
        code = raw.split("//", 1)[0].strip()
        if not code:
            continue
        upper = code.upper()
        if upper.startswith("START"):
            in_block = True
            continue
        if in_block:
            if upper == "END":
                in_block = False
            continue
        if upper.startswith("SOURCEPATH"):
            sourcepath = (mmp_dir / code.split(None, 1)[1].strip()).resolve()
        elif code.split(":")[0].strip().upper() == "SOURCE" or \
                upper.startswith("SOURCE "):
            for tok in code.split()[1:]:
                tok = tok.strip().replace("\\", "/")
                if not tok:
                    continue
                # A leading '/' is rooted at the current SOURCEPATH
                # (SOURCEPATH .. + /freetype2/... in this MMP).
                sources.append((sourcepath / tok.lstrip("/")).resolve())
    if not sources:
        raise SystemExit(f"{mmp}: no sources parsed")
    return sources


def build_include_tree():
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        for srcdir in dirs:
            if not srcdir.is_dir():
                raise SystemExit(f"missing include root: {srcdir}")
            for f in srcdir.iterdir():
                if not f.is_file():
                    continue
                for alias in (f.name, f.name.lower()):
                    link = d / alias
                    if not link.is_symlink() and not link.exists():
                        link.symlink_to(f.resolve())


def compile_one(src, obj, incs, defines, flags):
    cc = "g++" if src.suffix.upper() in (".CPP", ".CC", ".CXX") else "gcc"
    cmd = [cc] + flags
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    entsize, shnum, shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * entsize)
                for i in range(shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strsec = sections[sec[6]]
        strings = blob[strsec[4]:strsec[4] + strsec[5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                                "replace")
            if name and shndx != 0:
                result[name] = value
    return result


def text_end(elf):
    """End of .text as a code-relative offset (ELF vaddr - CODE_BASE)."""
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + 40 * i)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if
                names[s[0]:].split(b"\0", 1)[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def defined_symbols(objs):
    r = run("nm", "--defined-only", *[str(o) for o in objs])
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def undefined_symbols(objs):
    r = run("nm", "-u", *[str(o) for o in objs])
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


ENTRY_STUB = """/* Generated by build_freetype.py: DLL entry stub.  A PLUGIN DLL does
   no work at load; the E32 header only needs a valid entry offset. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_freetype.py: PE2 import thunks, one per IAT slot. */
.section .text
"""


def build(compile_only=False):
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    sources = mmp_sources(MMP) + sorted(IMPORTS.glob("*.cpp"))
    for s in sources:
        if not s.exists():
            raise SystemExit(f"missing source: {s}")
    n_cpp = sum(1 for s in sources if s.suffix.upper() == ".CPP")
    n_c = sum(1 for s in sources if s.suffix.lower() == ".c")
    n_stub = len(sources) - n_cpp - n_c
    print(f"[{NAME}] {MMP.name}: {len(sources)} sources "
          f"({n_cpp} C++ from src/FTRAST2.CPP, {n_c} FreeType 2.2.1 C, "
          f"{n_stub} owned port stubs)")

    # The last SYSTEMINCLUDE in FREETYPE.MMP is ../freetype2/include/freetype:
    # that is how <ftsnames.h> (no freetype/ prefix) resolves.
    incs = [INC_GEN, FT2 / "include", FT2 / "include" / "freetype",
            FT2 / "src", FONTSTORE / "inc", GDI / "inc",
            IMPORTS / "inc", IMPORTS / "inc" / "sys"] + \
        list(gb.GENUINE_INCLUDES)
    defines = list(gb.GENUINE_DEFINES)

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{NAME}_{src.stem}_{i}.o"
        print(f"[{NAME}] compile {src.name}")
        compile_one(src, obj, incs, defines, gb.COMPILE_FLAGS)
        objs.append(obj)

    undef = undefined_symbols(objs) - defined_symbols(objs)
    providers = []
    for key, deff in PROVIDER_DEFS:
        table = {}
        for ordinal, exp in gb.parse_def(deff):
            table.setdefault(exp, ordinal)
        providers.append((key, table))
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":
            continue  # provided by libgcc
        for key, table in providers:
            if sym in table:
                imports.append((key, sym, table[sym]))
                break
        else:
            unknown.append(sym)
    # group by provider in PROVIDER_DEFS order (the PE2 import section is one
    # block per DLL; the IAT slot order must match this list order)
    provider_order = {key: i for i, (key, _) in enumerate(PROVIDER_DEFS)}
    imports.sort(key=lambda imp: (provider_order[imp[0]], imp[1]))
    print(f"[{NAME}] imports: {len(imports)} from providers, "
          f"{len(unknown)} unresolved")
    for s in unknown:
        print(f"    unresolved {s}")
    if compile_only:
        return None
    if unknown:
        raise SystemExit(f"[{NAME}] unresolved symbols with no provider/stub: "
                         f"{unknown[:10]}")

    # -- exports: positional slots from the genuine eabi/ftU.def -------------
    # Ordinals marked ABSENT upstream (the internal typeinfo/vtable slots of
    # the helper classes, which -fno-rtti does not emit) keep their position
    # as null (0) export-directory entries -- exactly what the genuine image
    # leaves in those slots.
    exports = parse_ft_def(DEF_FILE)
    # Ordinal 1 is the ECOM plugin contract, not ftU.def's NewL: the genuine
    # client loads the plugin and takes RLibrary::Lookup(1) as
    # ImplementationGroupProxy(TInt&) (pluginfw Framework/frame/
    # UnloadPolicy.cpp:88 KImplementationGroupProxy = 1, :94/:108), then
    # CLoadManager::GetNewLPointerAndProxyTableRowL (loadmanager.inl:38-60)
    # calls that pointer to get the implementation table and scans it for the
    # implementation UID.  ftU.def's stale "@ 1" is CFreeTypeRasterizer::NewL,
    # which takes no TInt& and returns a rasterizer object: reinterpreted as
    # a proxy table the count never gets written, the scan finds no UID and
    # ECOM leaves KErrNotFound -- exactly the measured boot ph20c failure
    # (LEAVETRACE reason=-1 ra=CLoadManager::ImplementationObject1L+0x61,
    # after "ELoadLibrary C:\sys\bin\FREETYPE.dll ok").  Every TARGETTYPE
    # PLUGIN in this port binds ordinal 1 to _Z24ImplementationGroupProxyRi
    # from compiled source (genuine/avkon/build_akninit.py:94-96, the plugin
    # ECOM admitted and instantiated in earlier boots).  NewL itself is only
    # ever reached through the proxy table row, never by ordinal, so it
    # stays un-exported; ordinals 2..13 keep their ftU.def positions.
    KECOMProxyExport = KECOM_PROXY_EXPORT
    exports = [(o, KECOMProxyExport if o == 1 else n, a)
               for o, n, a in exports]
    defined = defined_symbols(objs)
    traps, fatal, absent = [], [], set()
    for ordinal, exp, is_absent in exports:
        if is_absent:
            absent.add(ordinal)
            continue
        if exp in defined:
            continue
        if exp in TRAP_EXPORTS:
            traps.append((ordinal, exp))
        else:
            fatal.append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{NAME}] exports with no source and no trap "
                         f"policy: {fatal[:4]}")

    extra_objs = []
    if traps:
        body = ["/* Generated by build_freetype.py: unimplemented export slot"
                "s (typeinfo, -fno-rtti). */\n.section .text\n"]
        for ordinal, exp in traps:
            body.append(
                f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{NAME}_traps.S", "".join(body)))
        print(f"[{NAME}] trapped export slots: "
              + ", ".join(n for _, n in traps))
    (OBJ / f"{NAME}_traps.json").write_text(json.dumps({
        "module": NAME,
        "trapped": [{"ordinal": o, "name": n} for o, n in traps],
        "absent_ordinals": sorted(absent),
    }, indent=1) + "\n")

    # export directory pad (inside .text, before the IAT)
    pad = OBJ / f"{NAME}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{NAME}_export_pad.o"
    compile_one(pad, pad_obj, incs, defines, gb.COMPILE_FLAGS)
    extra_objs.append(pad_obj)

    entry_obj = write_asm(OBJ / f"{NAME}_entry.S", ENTRY_STUB)

    # one thunk per import slot, in IAT order
    thunk_body = [THUNK_STUB]
    for _, sym, _ in imports:
        thunk_body.append(
            f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
            f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{NAME}_thunks.S", "".join(thunk_body))

    blocks = []
    for key, sym, ordinal in imports:
        if not blocks or blocks[-1][0] != key:
            blocks.append((key, []))
        blocks[-1][1].append(ordinal)

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + objs + [thunk_obj] + extra_objs

    # pass 1: measure .text (IAT slot symbols are ABS only after defsym)
    pass1 = OBJ / f"{NAME}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{NAME}] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{NAME}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots)")

    # final link
    elf = OBJ / f"{NAME}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    ld2 += [f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}"
            for k, (_, sym, _) in enumerate(imports)]
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{NAME}] final link failed")

    # exports: positional targets from the linked ELF
    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp, _abs in exports:
        if ordinal in absent:
            targets.append(0)
            continue
        if exp not in symbols:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp!r} missing "
                             f"from {elf}")
        target = symbols[exp] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{NAME}] export pad overlaps the IAT")

    # pack PE2 with the euser provider block, then make it a DLL with exports
    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=UID3))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, UID2, UID3,
                     uid_checksum(KDynamicLibraryUidValue, UID2, UID3))
    flags_v, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags_v | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<I", blob, 96)
    struct.pack_into("<I", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / "FREETYPE.DLL"
    out.write_bytes(blob)
    print(f"[{NAME}] exports={len(targets)} dir=code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile and report imports; no link/pack")
    args = ap.parse_args()
    out = build(compile_only=args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[{NAME}] e32read rejected {out}")
        print(f"[{NAME}] e32read: OK")


if __name__ == "__main__":
    main()
