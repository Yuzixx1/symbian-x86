#!/usr/bin/env python3
"""build_aplist.py -- build the GENUINE APLIST.DLL and APSERV.DLL as PE2 E32.

Sources are the unmodified upstream files named by the real MMPs in
upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture (read-only):

  group/APLIST.MMP   TARGETTYPE dll  SOURCEPATH ../aplist
                     UID 0x1000008D 0x11003A3C   -> ../aplist.dll
                     deffile aplist_legacy.def (the MMP's non-UIF branch)
  group/APSERV.MMP   TARGETTYPE dll  SOURCEPATH ../apserv
                     UID 0x1000008D 0x10003A3E   -> ../apserv.dll
                     deffile apserv_legacy.def (the MMP's non-UIF branch)

APSERV is the AppArc server body: its thread entry ApaServThreadStart (EXPORT_C,
apserv/APSSTART.CPP) and the server name KAppListServerName ("!AppListServer",
apserv/apsserv.h) are compiled in, so this image is the `!AppListServer` server.
It is built with the MMP's targettype, DLL, because the export directory is what
APSTART/APLIST/EIKSRV bind apserv.lib ordinals against -- the port loader rejects
exports on non-DLL images (variant/e32load.cpp:407).  Nothing here invents a
server-exe variant: the launch path is out of this chunk's scope.

Exports come from the genuine eabi defs those MMP DEFFILEs name in EABI form --
eabi/aplist_legacyu.def and eabi/apserv_legacyu.def.  Both are already
Itanium-mangled GCC names, i.e. exactly the mangling this toolchain emits, so the
def-name -> ELF-symbol map is the identity.

Conventions (compile flags, define set, include roots, link scripts, parse_def,
CODE_BASE) are imported from tools/genuine_build.py, the proven genuine-source
pipeline; PE2 packing with N provider import blocks is genuine/pack_multi.py;
the two-pass link that produces an image with BOTH many PE2 imports and a
genuine export directory is the one genuine/uikon/build_uikon.py uses.

Import stubs.  The dependencies APLIST/APSERV name that this tree has no body
for are declared in genuine/aplist/imports/inc (substitute headers, handwritten)
and given link stubs generated into genuine/aplist/imports/<module>_stubs.S --
one named symbol each, recorded in obj/<module>_stubs.json so
tools/r1_genuine_aplist_test.py can report exactly how much of each image is
genuine code.  Every other undefined symbol is bound as a PE2 import to the
provider whose genuine eabi .def exports it; the stream store is now such a
provider (ESTOR.DLL, eabi/estor3.def), with the old ESTOR substitutes retired.

Usage (from qemu-port/):
  python3 genuine/aplist/build_aplist.py                  # both images
  python3 genuine/aplist/build_aplist.py --module aplist
  python3 genuine/aplist/build_aplist.py --compile-only   # compile + report only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/aplist
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UPAPP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
UPUI = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
UPOS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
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
APLIST_SRC = AARCH / "aplist"
APSERV_SRC = AARCH / "apserv"
APGRFX = AARCH / "apgrfx"
APFILE = AARCH / "apfile"
APPARC = AARCH / "apparc"
APPUTILS = UPOS / "lowlevellibsandfws" / "apputils" / "inc"
ECOM = UPOS / "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc"
APMIME = UPOS / "genericservices" / "mimerecognitionfw" / "inc"
APMIME_SRC = UPOS / "genericservices" / "mimerecognitionfw" / "apmime"
UIKON = UPUI / "commonuisupport" / "uikon"
WSERV = GRAPH / "windowing" / "windowserver"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
SCREENDRIVER = GRAPH / "graphicsdeviceinterface" / "screendriver"
FSERV = KH / "userlibandfileserver" / "fileserver" / "inc"

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree -------------------------------------------------
# Symbian include spelling is case-insensitive on the reference platforms; the
# upstream tree keeps per-component inc/ dirs with uppercase names.  Rebuild the
# epoc32/include layout as a symlink tree (generated, not committed) so that
# <apaid.h> and "APAID.H" both resolve, and <ecom/ecom.h> keeps its directory.
CASEFOLD_DIRS = {
    "": [
        AARCH / "inc", AARCH / "traces",
        APLIST_SRC, APSERV_SRC, APGRFX, APFILE, APPARC,
        APPUTILS, APMIME,
        ECOM,
        WSERV / "inc",
        GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
        # the genuine stream store's headers (s32*.h): the estor substitutes
        # retired when ESTOR.DLL became a genuine provider
        REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
        / "persistentstorage" / "store" / "INC",
        UIKON / "coreinc",
        EKA / "include", FSERV,
        IMPORTS / "inc",
    ],
    # apsserv.h names <ecom/ecom.h> (uppercase source spelling), the plug-in
    # framework's own include directory is the only copy in the tree.
    "ecom": [ECOM, IMPORTS / "inc"],
    # <gdi.h>/<fbs.h>/<bitstd.h> reach into the graphics component's own include
    # prefix, exactly as the epoc32/include layout had it.
    # <graphics/windowserverconstants.h> and its siblings live in the window
    # server's own Graphics/ subdirectory (w32std.h includes them by that path).
    "graphics": [WSERV / "inc" / "graphics", WSERV / "inc" / "Graphics",
                 WSERV / "inc", GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc"],
    "Graphics": [WSERV / "inc" / "Graphics", WSERV / "inc" / "graphics",
                 WSERV / "inc", GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc"],
    "graphics/gdi": [GDI / "inc"],
    "Graphics/gdi": [GDI / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "graphics/fbs": [FBS / "inc"],
}

# APMIME is compiled in, not imported.  Both MMPs link apmime.lib, and importing
# it would mean a whole PE2 import block for the 4 symbols the app-list code
# actually uses.  APMIME is small enough to build outright: apmime/APMIME.MMP is
# four translation units (APMFNDR, APMREC, APMSTD, DATASTOR) that link nothing
# but euser/efsrv/estor/bafl/ecom -- all of which these images already bind or
# already substitute.  So TDataType, CApaDataRecognizer,
# CApaScanningDataRecognizer and CTypeStoreManager are genuine code in both
# images rather than an import block, with no stub standing in for them.
APMIME_SOURCES = [APMIME_SRC / name for name in
                  ("APMFNDR.CPP", "APMREC.CPP", "APMSTD.CPP", "DATASTOR.CPP")]

# --- modules, one per MMP --------------------------------------------------
MODULES = {
    "aplist": {
        "kind": "dll",
        # APLIST.MMP: TARGET aplist.dll, UID 0x1000008D 0x11003A3C,
        # CAPABILITY All -Tcb, SOURCEPATH ../aplist, and under
        # !SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK the aplappregfinder.cpp source and
        # the aplist_legacy.def deffile (the eabi spelling is aplist_legacyu.def).
        "uid2": 0x1000008D, "uid3": 0x11003A3C,
        "def": AARCH / "eabi" / "aplist_legacyu.def",
        "mmp": AARCH / "group" / "APLIST.MMP",
        "srcpath": APLIST_SRC,
        "sources": ["aplapplist.cpp", "aplapplistitem.cpp",
                    "aplappinforeader.cpp", "apsidchecker.cpp",
                    "apsiconcaptionoverride.cpp", "aplappregfinder.cpp"],
        "extra": APMIME_SOURCES,
        "incs": [AARCH / "inc", APLIST_SRC, APSERV_SRC, APGRFX, APFILE, APPARC,
                 APMIME],
        "extra_flags": ["-include", str(IMPORTS / "aplist_prefix.h")],
    },
    "apserv": {
        "kind": "dll",
        # APSERV.MMP: TARGET apserv.dll, UID 0x1000008D 0x10003A3E,
        # SOURCEPATH ../apserv, BASEADDRESS 0x43700000 (WINS only; the port's
        # PE2 images are not base-address bound), apserv_legacy.def under
        # !SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK -> eabi/apserv_legacyu.def.
        "uid2": 0x1000008D, "uid3": 0x10003A3E,
        "def": AARCH / "eabi" / "apserv_legacyu.def",
        "mmp": AARCH / "group" / "APSERV.MMP",
        "srcpath": APSERV_SRC,
        "sources": ["APSSERV.CPP", "APSSES.CPP", "APSSTD.CPP", "APSSCAN.CPP",
                    "APSSTART.CPP", "APSRECCACHE.cpp", "APSRECUTIL.CPP",
                    "APSCONSTDATA.CPP", "apsnnapps.cpp", "apsnnappupdates.cpp"],
        # APSSTART.CPP and APSSERV.CPP are port-owned instrumented copies
        # (RDebug trace: APSSTART of the RunServerL leave code, APSSERV of each
        # CApaAppArcServer::ConstructL step -- the -46 leave happens inside
        # ConstructL after StartL).  Upstream apserv/ is read-only.  The files
        # live in inc/ next to this script; every other source stays upstream.
        "src_overrides": {"APSSTART.CPP": HERE / "inc" / "APSSTART.CPP",
                          "APSSERV.CPP": HERE / "inc" / "APSSERV.CPP"},
        "extra": APMIME_SOURCES,
        "incs": [AARCH / "inc", APSERV_SRC, APLIST_SRC, APPARC, APGRFX, APMIME],
        # See imports/aplist_prefix.h: the genuine units assume the reference
        # SDK's header chain had already pulled in <ecom.h>/<estor.h>/<bautils.h>.
        "extra_flags": ["-include", str(IMPORTS / "aplist_prefix.h")],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# APGWGNAM.CPP is a port-owned copy with one port fix (see inc/APGWGNAM.CPP):
# this port's window server sets window group names longer than
# KMaxWindowGroupNameLength (525), so upstream ConstructFromWgIdL overflowed
# its TBuf scratch descriptor -- USER 11 (ETDes16Overflow) in TDes16::Copy,
# the BCTESTPANE USER 11 panic.  Upstream apgrfx/ is read-only.  The file
# lives in inc/ next to this script, the same mechanism as the APSSTART.CPP /
# APSSERV.CPP overrides above.  APGWGNAM.CPP compiles into APGRFX.DLL
# (genuine/appfw/build_appfw.py, which imports this module as `base`), so the
# override is a module-level entry every builder merges under its own
# per-module src_overrides (build_module below; per-module entries win).
APGWGNAM_SRC_OVERRIDES = {"APGWGNAM.CPP": HERE / "inc" / "APGWGNAM.CPP"}

# Provider images, in import-block resolution order.  Each provider's 1-based
# ordinal comes from its genuine eabi/gcc .def: the loader binds every IAT slot
# from the resident image its import block names (variant/e32load.cpp), so the
# def of the same distribution is the only correct ordinal order.  APLIST and
# APSERV are each other's provider (APLIST.MMP links apserv.lib for
# CApaAppListServer, APSERV.MMP links aplist.lib for CApaAppList) as well as
# the apparc/apfile/apgrfx dependencies the brief names.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    # The genuine window-server client.  APSERV's window-server surface is the
    # `RWsSession iWsSession` member (apserv/apsserv.h:181): its constructor and
    # Connect()/Close() must be WS32's own bodies.  A local "Connect returns
    # KErrNone" reported a session that does not exist, so a later WS32 call
    # would send on handle 0 and come back EBadHandle instead of the honest
    # "no window server" error.  The loader cap is 16 blocks
    # (variant/qemu_variant.h KE32MaxImportDlls), so WS32 fits alongside the
    # other providers; its resident image is genuine/build/WS32.DLL
    # (genuine/wserv/build_wserv.py).
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("bafl", UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("apparc", AARCH / "eabi" / "APPARCU.DEF"),
    ("apfile", AARCH / "eabi" / "apfile_legacyu.def"),
    ("apgrfx", AARCH / "eabi" / "apgrfx_legacyu.def"),
    ("aplist", AARCH / "eabi" / "aplist_legacyu.def"),
    ("apserv", AARCH / "eabi" / "apserv_legacyu.def"),
    # the genuine stream store: stream/store symbols bind ESTOR.DLL ordinals
    ("estor", REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
     / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("centralrepository", REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
     / "persistentstorage" / "centralrepository" / "eabi" /
     "CENTRALREPOSITORYU.DEF"),
    ("cone", UPUI / "lafagnosticuifoundation" / "cone" / "eabi" / "CONEU.DEF"),
]

# One import the ordered provider scan would bind to a slot the provider's own
# def declares empty.  apgrfx_legacyu.def:9 lists
# CApaAppList::InitListL(MApaAppListObserver*) at ordinal 8 NONAME ABSENT, so
# the scan stops at apgrfx (earlier in PROVIDER_DEFS than aplist) and binds
# APSERV's import to a slot the port's APGRFX.DLL fills with an
# E32MissingExport trap -- the proven boot failure at
# CApaAppArcServer::ConstructL -> CApaAppList::InitListL.  The genuine body is
# APLIST.DLL ordinal 19 (aplist_legacyu.def:20; APLIST is this driver's own
# first image, built and staged).  Bind this symbol to the aplist provider
# before the ordered scan, the same genuine-provider fix AVKON applied for
# its CRepository/AKNINIT imports (genuine/avkon/build_avkon.py) -- scoped to
# the one symbol so no other binding changes.
IMPORT_PROVIDER_OVERRIDES = {
    "_ZN11CApaAppList9InitListLEP19MApaAppListObserver": "aplist",
}

# Genuine export slots with no implementing symbol in this tree.  The slot MUST
# stay at its ordinal -- dropping one shifts every later export -- so it points
# at a trap that panics with the ordinal it was asked for.
NO_SOURCE_TRAP_PREFIXES = (
    "_ZTI",       # typeinfo objects: these images are built -fno-rtti
    "_ZTS",       # typeinfo name strings, same reason
    "_ZTV",       # vtables whose key function lives in another image
)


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


# The graphics chunk's substitute headers for the components this tree cannot
# contain (FNTSTR's fntstore.h, OPENFONT's openfont.h): fbs.h/bitdev.h/
# apgicnfl.h reach them through <fbs.h>, and aplappinforeader.h pulls <fbs.h> in
# for CApaMaskedBitmap.  Read-only from here -- the same reuse genuine/uikon/
# build_uikon.py already does -- and placed AFTER this chunk's own imports/inc so
# a name this chunk substitutes (s32*.h, estor.h, centralrepository.h) is never
# shadowed by the graphics chunk's version of it.
GFX_IMPORTS = PORT / "genuine" / "gdi" / "imports" / "inc"


def includes_for(mod):
    incs = list(mod["incs"]) + [INC_GEN, IMPORTS / "inc"] + \
        list(gb.GENUINE_INCLUDES)
    if GFX_IMPORTS.is_dir():
        incs.append(GFX_IMPORTS)
    return incs


def compiler_for(src):
    if src.suffix.upper() in (".CPP", ".CC", ".CXX", ".C"):
        return "g++"
    return gb.compiler_for(src)


def compile_one(src, obj, incs, defines, flags=None, extra_flags=()):
    cmd = [compiler_for(src)] + list(flags or gb.COMPILE_FLAGS)
    cmd += list(extra_flags)
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


def def_entries(path):
    """[(ordinal, name, absent)] from a genuine .def EXPORTS section.

    Same EXPORTS grammar as tools/genuine_build.py (plain, MSVC-decorated and
    alias names), plus the ABSENT keyword: the reference build writes
    `X @ 100 NONAME ABSENT` for an ordinal it deliberately leaves empty
    (aplist_legacyu.def's UIF-only slots), and that is the def's own statement
    that the slot has no body.  A dropped line would shift every later ordinal,
    so an unparseable line is fatal, never ignored.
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
/* Generated by genuine/aplist/build_aplist.py: DLL entry stub.  The genuine
   APLIST/APSERV images are resident DLLs with no E32Dll entry of their own
   (APLIST.MMP/APSERV.MMP declare TARGETTYPE DLL and no entrypoint); a resident
   DLL's work is done on demand through its exports. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

STUB_HEADER = """/* Generated by genuine/aplist/build_aplist.py: link stubs for the symbols the
   genuine APLIST/APSERV sources call but that no genuine object in this image
   defines -- the bodies live in libraries this tree does not contain
   (centralrepository, the apparc/apfile/apgrfx server internals).
   One distinct, named symbol each, declared here in genuine/aplist/imports/;
   list recorded in obj/{module}_stubs.json. */
"""


def build_module(name, mod, compile_only=False):
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    extra_flags = list(mod.get("extra_flags", []))
    sources = [mod["srcpath"] / s for s in mod["sources"]] + \
        list(mod.get("extra", [])) + sorted(IMPORTS.glob("*.cpp"))
    overrides = dict(APGWGNAM_SRC_OVERRIDES)
    overrides.update(mod.get("src_overrides", {}))
    sources = [overrides.get(src.name, src) for src in sources]
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        compile_one(src, obj, incs, defines, extra_flags=extra_flags)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs)
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":                       # libgcc
            continue
        override = IMPORT_PROVIDER_OVERRIDES.get(sym)
        if override:
            if override == name:
                raise SystemExit(f"[{name}] override for {sym} names this "
                                 f"image as its own provider")
            table = next((t for k, t in providers if k == override), None)
            if table is None:
                raise SystemExit(f"[{name}] override for {sym} names unknown "
                                 f"provider {override!r}")
            imports.append((sym, override, table[sym]))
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
        body = [f"/* Generated by genuine/aplist/build_aplist.py: unimplemented "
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

    # Any symbol that reaches here has no genuine body anywhere in the tree and no
    # hand-written unit under imports/ -- the fallback is a generated unit in
    # imports/ (this chunk's only writable stub surface), one zero-returning
    # symbol each.  The expected count is zero: imports/*.cpp is supposed to cover
    # every absent component explicitly, and tools/r1_genuine_aplist_test.py fails
    # the build if this list is not empty.
    stub_objs = []
    stub_src = IMPORTS / f"{name}_stubs.S"
    if stubs:
        stub_body = [STUB_HEADER.replace("{module}", name), ".section .text\n"]
        for sym in stubs:
            stub_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                             "    xor %eax, %eax\n    ret\n"
                             f".size {sym}, .-{sym}\n")
        # E32MissingExportTrap itself is imports/port_shims.cpp (User::Panic with
        # the ordinal): emitting it here too would make the link ambiguous.
        stub_body.append('.section .note.GNU-stack,"",@progbits\n')
        stub_objs.append(write_asm(stub_src, "".join(stub_body)))
    elif stub_src.exists():
        stub_src.unlink()                     # stale from an earlier build
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": stubs}, indent=1) + "\n")

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{name}] export pad asm failed")

    entry_obj = write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)
    thunk_body = ["/* Generated by genuine/aplist/build_aplist.py: PE2 import "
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
            f"KE32MaxImportDlls={K_MAX_IMPORT_DLLS}; move a provider's fewest "
            f"symbols to genuine/aplist/imports/ (see ecom_stub.cpp)")
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    # ../link_dll.ld plus ".init_array/.ctors discarded" -- see the .ld's comment.
    script = HERE / "link_dll_aplist.ld"
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + stub_objs + extra_objs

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
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default both)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    modules = args.module or ["aplist", "apserv"]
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
