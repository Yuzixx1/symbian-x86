#!/usr/bin/env python3
"""build_fbs.py -- build the GENUINE font & bitmap server (FBSERV.E32) and the
GENUINE screen driver (SCDV.DLL) as PE2 E32 images.

Sources are the unmodified upstream files named by the real MMPs in
upstream-symbian/oss.FCL.sf.os.graphics (read-only).  Nothing here writes to
upstream-symbian/ or kernelhwsrv/:

  fbs/fontandbitmapserver/group/FBSERV.MMP
      target fbserv.exe, uid 0x1000008C/0x10003A16, sourcepath ../sfbs
      -> genuine/build/FBSERV.E32
  graphicsdeviceinterface/screendriver/group/generic.mmp  (include scdv.mmh:
      linkas SCDV.DLL, UID 0x10003B19/0x100001EC, deffile SCDV.DEF)
      sourcepath ../sbit + ../sgeneric
      -> genuine/build/SCDV.DLL

Conventions (compile flags, define set, include roots, link scripts,
parse_def, CODE_BASE) come from tools/genuine_build.py; PE2 packing with N
provider imports comes from genuine/pack_multi.py (the landed N-DLL loader).
What this file adds:

1. The VBE-LFB adaptation of the screen driver (genuine/fbs/vbe/).
   The genuine generic screen driver reads its framebuffer geometry from
   HAL.DLL via HAL::Get(HALData::EDisplay*).  This port has no HAL.DLL and its
   only pixel path is variant/qemu_display.cpp display_lfb(), published to
   user space through UserSvr::ScreenInfo -> Exec::HalFunction(EHalGroupDisplay,
   EDisplayHalScreenInfo).  vbe/scdv_vbe.cpp answers the display HAL attributes
   from that bridge (the same way genuine/ewsrv/edisp_glue.cpp does for the
   kernel-side edisp driver) so the driver sources stay unmodified.  It also
   takes the non-GCE software path (no surfaceupdateclient / acceleration).

2. Link-only stubs for libraries the MMPs name but that this tree does not
   ship (hal for FBSERV, sgresource).  Headers the SDK would provide and the
   tree lacks (estor.h, barsc.h, ecom/, sgresource/) live in imports/inc/ as
   substitute headers.  The font store and the stream store are NOT stubbed:
   FNTSTR.DLL (built by genuine/fonts/fntstr/build_fntstr.py from the genuine
   fontstore sources) and ESTOR.DLL (built by genuine/estor/build_estor.py
   from the genuine store sources) are PE2 import providers, so FBSERV's
   CFontStore/CBitmapFont calls and every stream/store transfer bind to the
   genuine DLLs' export ordinals.  The retired estor_stub.cpp and s32*.h
   substitutes are kept as imports/*.retired.

Usage (from qemu-port/):
  python3 genuine/fbs/build_fbs.py                  # SCDV.DLL + FBSERV.E32
  python3 genuine/fbs/build_fbs.py --module scdv --compile-only
  python3 genuine/fbs/build_fbs.py --module scdv
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/fbs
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
VBE = HERE / "vbe"
OUT = PORT / "genuine" / "build"

FBS = UP / "fbs" / "fontandbitmapserver"
GDI = UP / "graphicsdeviceinterface" / "gdi"
BITGDI = UP / "graphicsdeviceinterface" / "bitgdi"
SCREENDRIVER = UP / "graphicsdeviceinterface" / "screendriver"
COMMONGFX = UP / "graphicsutils" / "commongraphicsheaders" / "inc"
SURFACEUPDATE = UP / "graphicscomposition" / "surfaceupdate" / "inc"
SG = UP / "graphicsresourceservices"
# The genuine font store, built by genuine/fonts/fntstr/build_fntstr.py into
# genuine/build/FNTSTR.DLL.  Not compiled from here: it is a PE2 import
# provider, and its genuine fontstore/inc headers replace the substitute
# fntstore.h/openfont.h so FBSERV's references mangle to the exact
# fntstr2U.def ordinals the loader binds.
FNTSTR = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" / \
    "fontservices" / "fontstore"
# The genuine ECOM client, built by genuine/ecom/build_ecom.py into
# genuine/build/ECOM.DLL.  Bound here as a PE2 import provider (option A,
# FONT_PROVISIONING_ANALYSIS.md section 5) so CFbTop::LoadOpenFontLibraries
# (FBSTOP.CPP:197 ListImplementationsWithRetry) can enumerate
# KUidOpenFontRasterizerPlunginInterface and install the genuine FreeType
# rasteriser -- the local KErrNotSupported link stub
# imports/ecom_stub.cpp used to answer every query with a leave.
OSSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
# The genuine stream store, built by genuine/estor/build_estor.py into
# genuine/build/ESTOR.DLL.  Bound here as a PE2 import provider (the same
# migration genuine/fonts/fntstr/build_fntstr.py made) so every store/stream
# transfer -- CBitwiseBitmap::ConstructL's RFileBuf/RStoreReadStream reads that
# decode .mbm files (the EIKSRVS LoadBitmapCursorsL gate), FBSMBMC's
# CShiftedFileStore cache opens -- executes the genuine ESTOR bodies instead of
# the link-only stub, which answered every transfer with KErrNotSupported.
# Its genuine INC headers (S32FILE.H/S32STD.H/...) replace the retired
# imports/inc s32*.h substitutes so the mangled references land on the exact
# estor3.def ordinals the loader binds from ESTOR.DLL.
STORE = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" / \
    "persistentstorage" / "store"
STORE_INC = STORE / "INC"

# --- casefold include tree -------------------------------------------------
# Genuine sources spell includes case-insensitively (<FBS.H> vs <fbs.h>, and
# <graphics/gdi/gdiconsts.h> for graphicsdeviceinterface/gdi/inc/gdiconsts.h).
# The epoc32/include layout is reconstructed as a symlink tree (generated,
# never committed) exactly as genuine/gdi/build_gdi.py does.
CASEFOLD_DIRS = {
    "": [FBS / "inc", SCREENDRIVER / "inc", SCREENDRIVER / "sgeneric",
         GDI / "inc", GDI / "lookuptable", BITGDI / "inc",
         COMMONGFX, SURFACEUPDATE, EKA / "include",
         KH / "halservices" / "hal" / "inc",
         KH / "userlibandfileserver" / "fileserver" / "inc",
         # The genuine fontstore headers: they shadow imports/inc's substitute
         # fntstore.h/openfont.h so FBSERV's references mangle to the exact
         # fntstr2U.def ordinals the loader binds from FNTSTR.DLL.
         FNTSTR / "inc",
         # The genuine stream-store headers, before imports/inc so any
         # substitute left there cannot shadow them.
         STORE_INC,
         IMPORTS / "inc"],
    "graphics": [GDI / "inc", FBS / "inc", FBS / "sfbs", SCREENDRIVER / "inc",
                 SCREENDRIVER / "sgeneric", GDI / "lookuptable",
                 COMMONGFX, SURFACEUPDATE, FNTSTR / "inc", STORE_INC,
                 IMPORTS / "inc"],
    "graphics/gdi": [GDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "sgresource": [SG / "graphicsresourceinterface" / "inc"],
    "ecom": [IMPORTS / "inc" / "ecom"],
}

# --- per-module build descriptions (taken from the MMPs) -------------------
MODULES = {
    # graphicsdeviceinterface/screendriver/group/generic.mmp (via scdv.mmh)
    "scdv": {
        "kind": "dll",
        "uid2": 0x10003B19, "uid3": 0x100001EC,
        "def": SCREENDRIVER / "eabi" / "SCDVU.DEF",
        "rtti": False,
        "srcsets": [
            (SCREENDRIVER / "sbit", [
                "BMDRAW.CPP", "BmDrawScaling.cpp", "BMDRAW1.CPP", "BMDRAW2.CPP",
                "BMDRAW4M.CPP", "BMDRAW4C.CPP", "BMDRAW8.CPP", "BMDRAW8M.CPP",
                "BMDRAW8C.CPP", "BMDRAW12.CPP", "BMDRAW16.CPP", "BMDRAW24.CPP",
                "BMDRAW24U.CPP", "BMDRAW32.CPP", "BMDRAW32A.CPP",
                "BMDRAW32PMA.cpp", "LUTAB.CPP", "Cdsb.cpp", "AccelSoft.cpp",
                "FastBlend.cpp"]),
            (SCREENDRIVER / "sgeneric", ["scnew.cpp", "accelhard.cpp",
                                        "accelbitmap.cpp"]),
        ],
        # generic.mmp's `MACRO SYMBIAN_GRAPHICS_GCE` selects the surface-update
        # (GCE) path.  The port has no surface-update server and owns the whole
        # framebuffer, so the classic non-GCE path is built -- the same one
        # group/scdv_switch.mmp picks as the emulator default.  It reads
        # HAL::Get(EDisplayMemoryAddress) + EDisplayOffsetToFirstPixel directly,
        # which is exactly what vbe/scdv_vbe.cpp answers from the VBE LFB.
        "defines": [],
        # linked-but-absent: generic.mmp picks up lookuptable.lib; the tree has
        # the genuine source (BITBMP/BMDRAW24U/FastBlend call it), so it is
        # compiled in rather than stubbed.
        "extra": [GDI / "lookuptable" / "lookuptable.cpp"],
        "incs": [SCREENDRIVER / "inc", SCREENDRIVER / "sgeneric",
                 SCREENDRIVER / "sbit", GDI / "inc", GDI / "lookuptable",
                 FBS / "inc", COMMONGFX, SURFACEUPDATE],
        "glue": [VBE / "scdv_vbe.cpp"],
    },
    # fbs/fontandbitmapserver/group/FBSERV.MMP
    "fbserv": {
        "kind": "server",
        "uid2": 0x1000008C, "uid3": 0x10003A16,
        # FBSERV.MMP: EPOCSTACKSIZE 16384, EPOCHEAPSIZE 0x10000 0x400000
        "stack": 16384, "heap_min": 0x10000, "heap_max": 0x2000000,
        # deffile fbserv.def only exports three KFbServ* data constants, and
        # the port loader rejects exports on non-DLL images
        # (variant/e32load.cpp:490).  The image is therefore built with no export
        # directory; restoring EXE exports is a loader change outside this chunk
        # (see README.md "FBSERV exports").
        "rtti": False,          # no libsupc++ in the port: typeinfo is trapped (see NO_SOURCE_TRAP_PREFIXES)
        "srcsets": [
            (FBS / "sfbs", ["FBSCLI.CPP", "FBSMAIN.CPP", "FBSTOP.CPP",
                            "BackGroundCompression.CPP", "SERVER.CPP",
                            "FBSMBMC.CPP", "ShiftedFileStore.cpp", "HASHMAP.CPP",
                            "glyphatlas.cpp",
                            # PILE.CPP must be compiled into FBSERV, not imported
                            # from FBSCLI.DLL: CChunkPile::ConstructL calls
                            # HAL::Get(HAL::EMemoryPageSize) and asserts
                            # iPageSize > 4 (sfbs/PILE.CPP:56-57), and the
                            # FBSCLI.DLL build (genuine/gdi) binds HAL::Get to
                            # its imports/port_shims.cpp stub, which answers 0 +
                            # KErrNotSupported -> Panic(EFbsPanicChunkError),
                            # i.e. the FBSERV reason=13 EFbsPanicChunkError
                            # startup death.  In this image HAL::Get is
                            # vbe/fbserv_vbe.cpp, which answers 4096, and the
                            # pile's @SYMPatchable constants are defined in
                            # vbe/fbserv_constants.cpp (data imports from
                            # FBSCLI.DLL would read thunk bytes -- see there).
                            "PILE.CPP"]),
            # patchableconstants.cpp is replaced by vbe/fbserv_constants.cpp:
            # KFbServSharedHeapMaxSize is a @SYMPatchable integrator value, and
            # this port's address space cannot hold the genuine 128 MB hybrid
            # shared-heap chunk (see that file's measurements).
        ],
        "defines": ["KFBSERVInitialHeapSize=0x10000",
                    "KFBSERVHeapGrowByMultiplier=4",
                    "KFBSERVSharedBitmapHashTableSizeInBits=12",
                    # FBSCLI.MMP:76 MACRO KMaxLargeBitmapAlloc=0x4000 -- the
                    # small/large section split read by the now in-image
                    # PILE.CPP (and genuine BITBMP.CPP).
                    "KMaxLargeBitmapAlloc=0x4000"],
        "incs": [FBS / "inc", FBS / "sfbs", FBS / "traces_FBSERV",
                 GDI / "inc", BITGDI / "inc", SCREENDRIVER / "inc",
                 GDI / "lookuptable", COMMONGFX, SURFACEUPDATE],
        # the port entry point (user/start.S -> app_main -> E32Main -> process_exit)
        "extra": [PORT / "user" / "start.S"],
        "glue": [VBE / "fbserv_vbe.cpp", VBE / "fbserv_startup.cpp",
                 VBE / "fbserv_constants.cpp"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  Each entry maps a provider key to the
# genuine .def whose ordinal order that provider's export directory uses; the
# landing N-DLL loader binds a slot from the provider its import block names.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("sg", SG / "graphicsresourceinterface" / "eabi" / "sgresourceu.def"),
    ("scdv", SCREENDRIVER / "eabi" / "SCDVU.DEF"),
    # The genuine file-server client.  FBSERV's font-file path connects an RFs
    # and opens/reads font files through it, so those must be genuine EFSRV
    # bodies: a local "RFs::Connect returns KErrNone" leaves the session handle
    # unbound, and any later traversal of that session faults in the kernel
    # (the GUIFIXTURE KERN-EXEC 0 class -- RFbsSession::DoConnect ->
    # RFs::ShareProtected on handle 0).  The eabi def is what every other
    # genuine builder in this port binds (gdi, bafl, estor, uikon, ...) and the
    # only one usable here: bx86/efsrvu.def carries MSVC-mangled names, so no
    # gcc symbol ever matched it and the port shim was the sole definition in
    # force.
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    # The genuine font store (genuine/build/FNTSTR.DLL, from
    # genuine/fonts/fntstr/build_fntstr.py): a PE2 import provider now, not a
    # stub.  Its fntstr2U.def ordinals are the ones the loader binds for every
    # CFontStore/CBitmapFont call, exactly as on real hardware.
    ("fntstr", REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" /
     "fontservices" / "fontstore" / "eabi" / "fntstr2U.def"),
    # The genuine stream store (genuine/build/ESTOR.DLL, from
    # genuine/estor/build_estor.py): a PE2 import provider now, not a stub.
    # Its estor3.def ordinals are the ones the loader binds for every
    # RReadStream/RWriteStream/CFileStore/RFileBuf transfer -- the imports/
    # estor_stub.cpp link stub (retired) answered each with KErrNotSupported,
    # which is the measured -5 that killed EIKSRVS at
    # CEikServAppUi::LoadBitmapCursorsL's CFbsBitmap::Load of the genuine
    # avkon2.mbm (CBitwiseBitmap::ConstructL -> CShiftedFileStore::FromL ->
    # stream reads), and equally blocked FNTBODY's .gdr font-file loading.
    ("estor", STORE / "eabi" / "estor3.def"),
    # The genuine ECOM client (genuine/build/ECOM.DLL, from
    # genuine/ecom/build_ecom.py): the provider whose ordinals the loader
    # binds for every REComSession call FBSERV makes.  Replaces the
    # imports/ecom_stub.cpp link stub (deleted): that stub made
    # CFbTop::LoadOpenFontLibraries' ListImplementationsWithRetry trap
    # KErrNotSupported three times, so CFontStore::InstallRasterizerL was
    # never called and no rasteriser (genuine/build/FREETYPE.DLL) could ever
    # be instantiated.
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" /
     "eabi" / "EComu.def"),
]

# Genuine export slots with no implementing source anywhere in this tree.
# Keeping the slot (trapped) is what preserves every later ordinal.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI", "_ZTS",               # typeinfo objects (see rtti note below)
    "_ZTV",                       # vtables: emitted with -frtti where a key
                                  # function exists; trapped where it does not
    "_ZN19CDirectScreenBitmap",
    "_ZN28CHardwareGraphicsAccelerator",
    "_ZN15RHardwareBitmap",
    "_ZN10CChunkPile",
    "_ZNK10CChunkPile",
    "_ZN18RGlyphDataIterator",
    "_ZNK18RGlyphDataIterator",
    "_ZN18RGlyphMetricsArray",
    "_ZNK18RGlyphMetricsArray",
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
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())
    # substitute SDK headers under their <graphics/...> spelling too
    graphics = INC_GEN / "graphics"
    for f in (IMPORTS / "inc").glob("*.h"):
        link = graphics / f.name.lower()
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
/* Generated by build_fbs.py: image entry stub.  A DLL's real work is done on
   demand; a server's port startup (user/start.S) calls main(). */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_fbs.py: PE2 import thunks (one per import slot). */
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
    FROM), but two genuine files need a local copy: glyphatlas.h does not compile
    with gcc (`friend CGlyphAtlas::CGlyphAtlas(TInt);`, which RVCT accepted), and
    FBSTOP.CPP relies on a stack CArrayFixBase being zero, which genuine EKA
    leaves to the allocator (see FBSTOP.CPP there and README.md).  Compiling
    through a symlink view lets a corrected copy under patched/ shadow the
    original *including for quoted includes*, because gcc resolves "..." relative
    to the path it opened.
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
    sources += list(mod.get("extra", []))
    sources += list(mod["glue"])
    sources += sorted(IMPORTS.glob("*.cpp"))
    sources += sorted(VBE.glob("*.S"))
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

    # The two __init_array bounds are defined by the link script
    # (genuine/link_server.ld folds .init_array into .data behind them, the
    # shape genuine/wserv/link_wserv.ld established); at object level they are
    # only weak references from user/start.S, exactly like __divdi3 a
    # linker-provided symbol rather than an unresolved one.
    undef = undefined_in(objs) - defined_symbols(objs) \
        - {"__divdi3", "__init_array_start", "__init_array_end"}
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
    globals()["_UNKNOWN_" + name] = unknown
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
    # -- exports (DLLs only: the loader rejects them on EXE/server images) ----
    exports = gb.parse_def(mod["def"]) if mod.get("def") else []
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
        body = ["/* Generated by build_fbs.py: unimplemented genuine export "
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

    # A DLL has no process entry point: give it a `ret` stub so the E32 header's
    # entry offset points at valid code.  An EXE/server enters through the port's
    # user/start.S (listed in the module's "extra"), which calls app_main(); its
    # _start must not be shadowed here.
    entry_objs = []
    if mod["kind"] == "dll":
        entry_objs.append(write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB))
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

    script = gb.LINK_SCRIPTS["dll" if mod["kind"] == "dll" else "server"]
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
    if mod["kind"] == "dll":
        struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                         mod["uid3"],
                         uid_checksum(KDynamicLibraryUidValue, mod["uid2"],
                                      mod["uid3"]))
        flags_v, = struct.unpack_from("<I", blob, 44)
        struct.pack_into("<I", blob, 44, flags_v | KImageDll)
    if exports:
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
    # FBSERV.MMP's EPOCSTACKSIZE/EPOCHEAPSIZE: pack_multi stamps the generic
    # 4K/1M/8K triple (header +48..+68); FBSERV needs 16K stack or the server
    # overflows in FBSERVER's own deep glyph/font paths.
    struct.pack_into("<3i", blob, 56, mod.get("heap_min", 4096),
                     mod.get("heap_max", 1048576), mod.get("stack", 8192))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    suffix = ".DLL" if mod["kind"] == "dll" else ".E32"
    out = OUT / f"{name.upper()}{suffix}"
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
    ap.add_argument("--keep-going", action="store_true",
                    help="keep building the other module after one fails")
    args = ap.parse_args()

    modules = args.module or ["scdv", "fbserv"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    euser = euser_ordinals()
    built, failed = [], []
    for name in modules:
        try:
            out = build_module(name, MODULES[name], euser, args.compile_only)
        except SystemExit as exc:
            if not args.keep_going:
                raise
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
