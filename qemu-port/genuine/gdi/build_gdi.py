#!/usr/bin/env python3
"""build_gdi.py -- build the GENUINE graphics DLLs (gdi, bitgdi, fbscli) as PE2 E32.

Sources are the unmodified upstream files named by the real MMPs in
upstream-symbian/oss.FCL.sf.os.graphics (read-only):

  graphicsdeviceinterface/gdi/group/GDI.MMP        -> ../sgdi      -> gdi.dll
  graphicsdeviceinterface/bitgdi/group/BITGDI.MMP  -> ../sbit      -> bitgdi.dll
  fbs/fontandbitmapserver/group/FBSCLI.MMP         -> ../sfbs      -> fbscli.dll

The MMP `DEFFILE` names (GDI2.def, BITGDI2.DEF, FBSCLI2.DEF) are dangling
upstream, so exports come from the {eabi}/ {GDI2U.def, BITGDI2U.DEF,
FBSCLI2U.DEF} files instead: those are the Itanium-mangled GCC names, i.e. the
same mangling this toolchain produces (see --export-map for any exception).

Conventions (compile flags, define set, include roots, link scripts,
parse_def, CODE_BASE) are taken directly from tools/genuine_build.py, the
proven genuine-source pipeline; PE2 packing with N EUSER ordinals is
genuine/pack_multi.py.  What is added here is the piece neither provides:
a DLL image that has BOTH many EUSER imports and a genuine export directory.

Components that are linked by the MMPs but absent from this tree (bafl
-- and the SDK headers estor.h/openfont.h/barsc.h/barsread.h/
bautils.h) are supplied as link-only stubs under genuine/gdi/imports/.  EFSRV
is NOT one of them: the file-server client is a PE2 provider
(kernelhwsrv/userlibandfileserver/fileserver/eabi/efsrvu.def), so every
RFs::Connect/Close/GetSystemDrive reference in these images binds the genuine
EFSRV.DLL export instead of the fabricated "no file server" stub that used to
live in imports/port_shims.cpp.  The
font store is NOT stubbed any more: FNTSTR.DLL (built by
genuine/fonts/fntstr/build_fntstr.py from the genuine fontstore sources) is a
PE2 import provider here, so every CBitmapFont/CFontStore call the graphics
client code makes binds to the genuine DLL's export ordinals -- the client
sources are compiled against the genuine fontstore/inc headers so the mangled
references match those ordinals exactly.  palette/
linebreak/lookuptable have genuine sources in the tree and are compiled in
(their upstream packaging as separate DLLs is a distribution detail, not a
source dependency).

Usage (from qemu-port/):
  python3 genuine/gdi/build_gdi.py                 # all three DLLs
  python3 genuine/gdi/build_gdi.py --module gdi --compile-only
  python3 genuine/gdi/build_gdi.py --module gdi
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/gdi
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (compile flags/defines/link scripts)
import pack_multi                     # noqa: E402  (PE2 packer, N EUSER ordinals)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

GDI = UP / "graphicsdeviceinterface" / "gdi"
BITGDI = UP / "graphicsdeviceinterface" / "bitgdi"
FBS = UP / "fbs" / "fontandbitmapserver"
SCREENDRIVER = UP / "graphicsdeviceinterface" / "screendriver"
PALETTE = UP / "graphicsdeviceinterface" / "colourpalette"
SG = UP / "graphicsresourceservices"
# The genuine font store, built by genuine/fonts/fntstr/build_fntstr.py into
# genuine/build/FNTSTR.DLL.  Not compiled from here: it is a PE2 import
# provider, exactly like the resident graphics DLLs above, and its genuine
# fontstore/inc headers replace the substitute fntstore.h/openfont.h so the
# mangled references match the fntstr2U.def ordinals the loader binds.
FNTSTR = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" / \
    "fontservices" / "fontstore"
# The genuine stream store, built by genuine/estor/build_estor.py into
# genuine/build/ESTOR.DLL: a PE2 import provider (the migration
# genuine/fonts/fntstr/build_fntstr.py made).  FBSCLI.DLL's
# CBitwiseBitmap::ConstructL -- the .mbm decode behind CFbsBitmap::Load, the
# EIKSRVS LoadBitmapCursorsL gate -- streams through RFileBuf/RStoreReadStream
# and must run the genuine ESTOR bodies; the retired imports/estor_stub.cpp
# answered every transfer with KErrNotSupported (-5).  The genuine store INC
# headers replace the retired imports/inc s32*.h substitutes so the mangled
# references land on the exact estor3.def ordinals the loader binds.
STORE = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" / \
    "persistentstorage" / "store"
STORE_INC = STORE / "INC"

# --- casefold include tree -------------------------------------------------
# Genuine sources say <gdi.h>, <bitstd.h>, <graphics/lookuptable.h> ... while
# the upstream tree stores uppercase/suffixed names in per-component inc/ dirs.
# The epoc32/include layout is reconstructed as a symlink tree (generated, not
# committed) so service headers and their lowercase <...> spellings both work.
CASEFOLD_DIRS = {
    "": [GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
         PALETTE / "inc", GDI / "lookuptable",
         EKA / "include", KH / "halservices" / "hal" / "inc",
         KH / "userlibandfileserver" / "fileserver" / "inc",
         # The genuine fontstore headers: they shadow imports/inc's substitute
         # fntstore.h/openfont.h so client references mangle to the exact
         # fntstr2U.def names the loader binds from FNTSTR.DLL.
         FNTSTR / "inc",
         # The genuine stream-store headers (s32std.h/s32file.h/...): the
         # retired imports/inc substitutes must never shadow them.
         STORE_INC],
    "graphics": [GDI / "inc", FBS / "inc", FBS / "sfbs", SCREENDRIVER / "inc",
                 GDI / "lookuptable", FNTSTR / "inc", STORE_INC],
    "graphics/gdi": [GDI / "inc"],
    "sgresource": [SG / "graphicsresourceinterface" / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "ecom": [IMPORTS / "inc" / "ecom"],
}

# --- per-module build descriptions (from the MMPs) -------------------------
MODULES = {
    "gdi": {
        "uid2": 0x1000008D, "uid3": 0x10003B15,
        "def": GDI / "eabi" / "GDI2U.def",
        "srcpath": GDI / "sgdi",
        "sources": ["FONT.CPP", "GDIMAIN.CPP", "LINE.CPP", "PALETTE.CPP",
                    "PICTURE.CPP", "PRINTGDI.CPP", "RGB.CPP", "TFSTORE.CPP",
                    "ZOOMFAC.CPP", "BIDI.CPP", "BidiCompact.cpp", "BidiText.cpp",
                    "BidiCopy.cpp", "BidiVisual.cpp", "GlyphSel.cpp",
                    "FontArabic.cpp", "FontThai.cpp", "FontIndic.cpp",
                    "ShaperCli.cpp", "GDI.CPP", "hextree.cpp"],
        "incs": [GDI / "inc", GDI / "sgdi"],
        # LINKED-BUT-ABSENT libraries: genuine sources where the tree has them
        "extra": [GDI / "sgdi" / "LineBreak.cpp",
                  GDI / "sgdi" / "LinebreakComplex.cpp",
                  GDI / "lookuptable" / "lookuptable.cpp",
                  PALETTE / "src" / "palette.cpp"],
    },
    "bitgdi": {
        "uid2": 0x1000008D, "uid3": 0x10003B18,
        "def": BITGDI / "eabi" / "BITGDI2U.DEF",
        "srcpath": BITGDI / "sbit",
        "sources": ["BITBLT.CPP", "BITMAPDV.CPP", "BitmapSpec.cpp", "DRAWBMP.CPP",
                    "ELLIPSE.CPP", "FBSERVDV.CPP", "FONTBMP.CPP", "GRAPHICS.CPP",
                    "LINE.CPP", "MAIN.CPP", "PIEARC.CPP", "POLYGON.CPP", "RECT.CPP",
                    "ROUNDREC.CPP", "SCREENDV.CPP", "TEXT.CPP", "VERTEXT.CPP",
                    "accelsoftbc.cpp"],
        "incs": [BITGDI / "inc", BITGDI / "sbit"],
        "extra": [GDI / "lookuptable" / "lookuptable.cpp",
                  PALETTE / "src" / "palette.cpp"],
    },
    "fbscli": {
        "uid2": 0x1000008D, "uid3": 0x10003A15,
        "def": FBS / "eabi" / "FBSCLI2U.DEF",
        "srcpath": FBS / "sfbs",
        "sources": ["BITBMP.CPP", "BITCOMP.CPP", "BITBMPEX.CPP", "BMPASTR.CPP",
                    "BMPUTIL.CPP", "FBSBMP.CPP", "FBSFONT.CPP", "PILE.CPP",
                    "SESSION.CPP", "TFSTORE.CPP", "FbsRalc.cpp", "fbshelper.cpp",
                    "ShiftedFileStore.cpp", "BitmapCompr.cpp",
                    "patchableconstantscli.cpp", "fbsglyphdataiterator.cpp",
                    "fbsglyphmetricsarray.cpp"],
        "incs": [FBS / "inc", FBS / "sfbs", FBS / "traces_FBSCLI"],
        # FBSCLI.MMP MACRO lines, which bldmake turns into compiler defines.
        "defines": ["KMaxLargeBitmapAlloc=0x4000", "KCompressionThreshold=205"],
        "extra": [GDI / "lookuptable" / "lookuptable.cpp",
                  PALETTE / "src" / "palette.cpp",
                  # FBSCLI.MMP links fbsrasterizer.lib; the tree ships the
                  # rasteriser stub as its own component (stubrasterizer.mmp),
                  # so it is compiled into fbscli rather than a 4th DLL.
                  FBS / "sfbs" / "stubrasterizer.cpp"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  gdi.dll is a PE2 provider for
# bitgdi/fbscli and fbscli.dll for bitgdi (the loader resolves imports per
# named DLL now), so a caller's undefined symbol is bound by the genuine .def
# ordinal of the same mangled name in whichever provider exports it.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    # The genuine file-server client.  FBSCLI's RFbsSession::Connect() opens a
    # real file-server session (SESSION.CPP:153) and then calls
    # RFs::ShareProtected on it (SESSION.CPP:373), so its RFs has to be the
    # genuine EFSRV RFs and not a local stub: a stub that returns KErrNone
    # leaves the session handle unbound and ShareProtected reaches
    # ExecHandler::SessionShare -> K::ObjectFromHandle(0) -> KERN-EXEC 0.
    # Reached by all three images: gdi/bitgdi PRINTGDI/SESSION code calls
    # RFs::Connect too.  The resident EFSRV.DLL is staged next to these images
    # (tools/r1_genuine_gui_boot_test.py DLL_STAGE).
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("sg", SG / "graphicsresourceinterface" / "eabi" / "sgresourceu.def"),
    ("scdv", SCREENDRIVER / "eabi" / "SCDVU.DEF"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    # The genuine font store (genuine/build/FNTSTR.DLL, from
    # genuine/fonts/fntstr/build_fntstr.py): a PE2 import provider now, not a
    # stub.  Its fntstr2U.def ordinals are the ones the loader binds for every
    # CBitmapFont/CFontStore call, exactly as on real hardware.
    ("fntstr", FNTSTR / "eabi" / "fntstr2U.def"),
    # The genuine stream store (genuine/build/ESTOR.DLL, from
    # genuine/estor/build_estor.py): a PE2 import provider now, not a stub.
    # Its estor3.def ordinals are the ones the loader binds for every
    # RReadStream/RWriteStream/CFileStore/RFileBuf transfer; the retired
    # imports/estor_stub.cpp answered each with KErrNotSupported, which is
    # the measured -5 leave at CShiftedFileStore::FromL that killed EIKSRVS
    # at CEikServAppUi::LoadBitmapCursorsL's CFbsBitmap::Load of avkon2.mbm.
    ("estor", STORE / "eabi" / "estor3.def"),
]


def provider_exports():
    """[(key, {mangled name: 1-based ordinal})] for the graphics providers."""
    out = []
    for key, deff in PROVIDER_DEFS:
        if key == "euser":
            continue                       # EUSER is parsed separately
        out.append((key, {name: ordinal for ordinal, name in gb.parse_def(deff)}))
    return out


def run(*args, **kw):
    # The harness exports an LD_LIBRARY_PATH that points at its own bundled
    # libstdc++; inheriting it breaks the host cc1plus. Strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def build_include_tree():
    """Recreate the epoc32/include layout as a lowercase symlink tree.

    Symbian include spelling is case-insensitive on the reference platforms, so
    each header also gets a "case preserved, extension lowercased" alias
    (FbsMessage.H -> FbsMessage.h), which is how genuine sources spell quoted
    includes such as "FbsMessage.h".
    """
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        for srcdir in dirs:
            for f in srcdir.iterdir():
                if not f.is_file():
                    continue
                for alias in (f.name.lower(), f.stem + f.suffix.lower()):
                    link = d / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())
    # The substitute SDK headers are also reachable with the <graphics/...>
    # prefix the sources use (e.g. <graphics/shaperparams.h>), but only under
    # names no real header already provides.
    graphics = INC_GEN / "graphics"
    graphics.mkdir(parents=True, exist_ok=True)
    for f in (IMPORTS / "inc").glob("*.h"):
        link = graphics / f.name.lower()
        if not link.exists() and not link.is_symlink():
            link.symlink_to(f.resolve())


def includes_for(mod):
    incs = [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
           [IMPORTS / "inc"]
    return incs


def compiler_for(src):
    # Symbian sources are named with uppercase extensions (.CPP); accepted.
    if src.suffix.upper() in (".CPP", ".CC", ".CXX", ".C"):
        return "g++"
    return gb.compiler_for(src)


def compile_flags(mod):
    """genuine_build.py's flag set, with the module's overrides applied.

    The genuine {eabi} .def files export `_ZTI*` typeinfo objects (the ARM/EABI
    build emitted them), so RTTI is enabled for the DLLs: without it the
    typeinfo symbols exist in no object and the export table would have to
    skip those ordinals.
    """
    flags = list(gb.COMPILE_FLAGS)
    if mod.get("rtti"):
        flags = [f for f in flags if f != "-fno-rtti"] + ["-frtti"]
    return flags


def compile_one(src, obj, incs, defines, flags=None):
    cc = compiler_for(src)
    cmd = [cc] + (flags or gb.COMPILE_FLAGS)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    r = run(*cmd)
    if r.returncode:
        raise SystemExit(f"compile failed: {src}")


def undefined_symbols(objs):
    """Symbols referenced but defined by no object in this set."""
    return undefined_in(objs) - defined_symbols(objs)


def defined_symbols(objs):
    r = run("nm", "--defined-only", *objs)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if parts:
            out.add(parts[-1])
    return out


def undefined_in(objs):
    r = run("nm", "-u", *objs)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if parts:
            out.add(parts[-1])
    return out


# Genuine export slots with no implementing source anywhere in this tree.
# Keeping the slot (trapped) is what preserves every later ordinal.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI",                       # RTTI objects; -fno-rtti images emit none
    "_ZN18RGlyphDataIterator",    # in gdi's .def, implemented by no file
    "_ZNK18RGlyphDataIterator",
    "_ZN18RGlyphMetricsArray",
    "_ZNK18RGlyphMetricsArray",
    "_ZN10CChunkPile",            # chunk-pile defragmentation: FBSERV-side
    "_ZNK10CChunkPile",           # only, not implemented in sfbs here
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


# --- link / pack ---------------------------------------------------------
# A genuine DLL needs two things no existing tool combines: several EUSER
# imports (genuine/pack_multi.py) and a real export directory
# (tools/genuine_build.py --def).  The classes below do exactly that and
# nothing else: compile/link conventions come from genuine_build.py, the PE2
# image from pack_multi.pack(), and the export directory patch mirrors
# genuine_build.patch_exports().
ENTRY_STUB = """
/* Generated by build_gdi.py: DLL entry stub.  The E32 header needs an entry
   offset inside the code section; a DLL's real work is done on demand. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_gdi.py: EUSER PE2 import thunks (one per import). */
.section .text
"""


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    r = run("gcc", "-m32", "-c", str(path), "-o", str(obj))
    if r.returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def text_end(elf):
    """End offset (from CODE_BASE) of the .text section of a linked ELF."""
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40) for i in range(shnum)]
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
            name_off, value, _, info, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def build_module(name, mod, euser, compile_only=False):
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    flags = compile_flags(mod)
    sources = [mod["srcpath"] / s for s in mod["sources"]] + list(mod["extra"]) \
        + sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines, flags)
        objs.append(obj)

    undef = undefined_symbols(objs)
    # Provider resolution: EUSER ordinals first, then the genuine graphics libs
    # this chunk builds (gdi exports GDI2U.def, fbscli exports FBSCLI2U.DEF).
    # Anything else must come from the stubs under genuine/gdi/imports/.
    graphics = provider_exports()
    provider_order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports = []
    unknown = []
    for sym in sorted(undef):
        if sym == "__divdi3":                       # libgcc
            continue
        if sym in euser:
            imports.append((sym, "euser", euser[sym]))
            continue
        for key, table in graphics:
            if key != name and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    # Group by provider (one PE2 import block per DLL; the loader ceiling is
    # KE32MaxImportDlls, 8), keeping symbol order stable inside each block.
    imports.sort(key=lambda i: (provider_order[i[1]], i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"other={len(unknown)}")
    for s in unknown:
        print(f"    {s}")
    if compile_only:
        return None
    if unknown:
        raise SystemExit(f"[{name}] unresolved symbols with no provider: {unknown[:6]}")

    # -- exports come from the genuine eabi .def (Itanium-mangled) ----------
    exports = gb.parse_def(mod["def"])
    mapping = dict(mod.get("export_map", {}))

    # A few genuine export slots have no source in this tree at all: the
    # _ZTI* typeinfo objects (built here with -fno-rtti, so no image contains
    # them) and RGlyphDataIterator/RGlyphMetricsArray, which appear in gdi's
    # .def but are implemented by no file in oss.FCL.sf.os.graphics.  Their
    # ordinals are kept -- dropping them would shift every later export -- and
    # they are filled with an explicit trap so a caller faults with a named
    # panic instead of jumping into whatever code happened to follow.
    defined = defined_symbols(objs)
    missing = [(o, n) for o, n in exports if mapping.get(n, n) not in defined]
    traps = [(o, n) for o, n in missing if trappable(n)]
    fatal = [(o, n) for o, n in missing if not trappable(n)]
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:6]} (add an explicit --export-map entry)")
    if traps:
        trap_body = ["/* Generated by build_gdi.py: unimplemented genuine export "
                     "slots. */\n.section .text\n"]
        for ordinal, exp in traps:
            trap_body.append(
                f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                f".size {exp}, .-{exp}\n")
        trap_body.append('.section .note.GNU-stack,"",@progbits\n')
        trap_obj = write_asm(OBJ / f"{name}_traps.S", "".join(trap_body))
        all_objs_extra = [trap_obj]
        # Record which slots were trapped, so tools/r1_genuine_gdi_test.py can
        # tell a deliberate trap from code that merely looks suspicious.
        (OBJ / f"{name}_traps.json").write_text(json.dumps(
            {"module": name, "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
            indent=1) + "\n")
        print(f"[{name}] {len(traps)} export slots trapped (no source in tree): "
              + ", ".join(n for _, n in traps[:4])
              + (" ..." if len(traps) > 4 else ""))
    else:
        (OBJ / f"{name}_traps.json").write_text(
            json.dumps({"module": name, "trapped": []}, indent=1) + "\n")
        all_objs_extra = []

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    compile_one(pad, pad_obj, incs, defines, flags)

    entry_obj = write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)
    # One thunk per import slot, in IAT order: the thunk jumps through the PE2
    # slot, which the loader overwrites with that provider's export address.
    thunks_src = OBJ / f"{name}_thunks.S"
    thunk_body = [THUNK_STUB]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(thunks_src, "".join(thunk_body))

    # PE2 import blocks, IAT order preserved: [(provider, [ordinals]), ...]
    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + all_objs_extra

    # -- pass 1: measure .text (thunk slots are ABS symbols, not yet defined) --
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] \
        + [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")

    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots from {len(blocks)} provider(s), "
          f"{iat_start + 4*len(imports):#x} end)")

    # -- final link: IAT slots are absolute symbols at CODE_BASE+iat_start ----
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4*k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    # -- exports: resolve every .def name to a real ELF symbol, loudly -------
    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        sym = mapping.get(exp, exp)
        if sym not in symbols:
            raise SystemExit(
                f"[{name}] export {ordinal} {exp!r} -> ELF symbol {sym!r} not "
                f"found; add it to the module's export_map")
        target = symbols[sym][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")

    # -- pack: PE2 image with N EUSER ordinals, then make it a DLL -----------
    image = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                      uid3=mod["uid3"]))
    blob = image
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
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this DLL (repeatable; default all)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report undefined symbols only")
    args = ap.parse_args()

    modules = args.module or ["gdi", "bitgdi", "fbscli"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    euser = euser_ordinals()
    built = []
    for name in modules:
        out = build_module(name, MODULES[name], euser, args.compile_only)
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
