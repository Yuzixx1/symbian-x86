#!/usr/bin/env python3
"""build_aknskinsrv.py -- build the GENUINE AknSkinSrv images as PE2 E32.

Sources are the unmodified upstream files named by the real MMPs in
upstream-symbian/oss.FCL.sf.mw.uiresources/skins/AknSkins (read-only):

  group/AknSkinSrv.mmp   TARGET aknskinsrv.dll, TARGETTYPE dll,
                         UID 0x1000008D 0x10005A35, SOURCEPATH ../srvsrc,
                         27 sources, DEFFILE ../EABI/ (EABI/AKNSKINSRVU.DEF,
                         199 Itanium-mangled NONAME exports)
      -> AKNSKINSRV.DLL  (the skin server body: CAknsSrv, the chunk
                         maintainer/lookup pair, the session, settings,
                         wallpaper cache -- everything AKNSKINS.DLL used to
                         stand in for)

  group/AknSkinSrvMain.mmp  TARGET AknSkinSrv.exe, TARGETTYPE exe,
                         UID 0x1000008D 0x10207114, SOURCEPATH ../srvsrc,
                         1 source (AknsSrvMain.cpp: E32Main -> CAknsSrv::
                         ThreadStart), epocstacksize 0x5000,
                         epocheapsize 0x1000 0x1000000
      -> AKNSKINSRVMAIN.EXE  (a separate E32 image, exactly as the genuine
                         device build ships it; it imports CAknsSrv::
                         ThreadStart from AKNSKINSRV.DLL, genuine EABI
                         ordinal 110)

Conventions are the proven genuine-source pipeline: tools/genuine_build.py
flags/defines, a generated casefold include tree, positional genuine EABI
export tables (-fno-rtti-free toolchain slots trapped), PE2 packing with one
import block per resident provider via genuine/pack_multi.py, and e32read.py
validation.  EXE packing follows the genuine/apsexe recipe (uid1
KExecutableImageUidValue, MMP stack/heap stamped, no export directory).

Providers follow the MMP's LIBRARY line and are bound ONLY when their genuine
image is resident in genuine/build/: EUSER, EFSRV, BAFL, GDI, BITGDI, FBSCLI,
WS32, HAL, CENTRALREPOSITORY, ECOM, ESTOR, APPARC, APGRFX, APSERV, APFILE,
APLIST, AVKON, AKNICON, AKNSKINS.  Small genuine components whose genuine
sources ARE in the workspace are compiled in, not stubbed (the aplist/APMIME
recipe): abclient (4 sources) and cenrepnotifhandler (1 source).

Components the workspace has NO genuine source for -- drmhelper, DRMRights,
caf/cafutils, ImageConversion, BitmapTransforms, SvgEngine, IclExtJpegApi,
xmlframework, sbeclient, PlatformEnv, disknotifyhandler, platformver --
become zero-returning port stubs declared by this chunk's substitute headers
in imports/inc/ and generated into imports/aknskinsrv_stubs.S, with the
manifest in obj/aknskinsrv_stubs.json.  Nothing is invented: every absent
component is reported by tools/r1_genuine_aknskinsrv_test.py.

Port glue (this chunk's only non-upstream code, all under genuine/aknskinsrv/):
  imports/port_shims.cpp       -- operator new/delete arena + E32MissingExportTrap
  imports/aknskinsrvmain_glue.cpp -- app_main(): calls the genuine E32Main
  imports/inc/*                -- substitute headers for the absent components

Usage (from qemu-port/):
  python3 genuine/aknskinsrv/build_aknskinsrv.py
  python3 genuine/aknskinsrv/build_aknskinsrv.py --module aknskinsrvmain
  python3 genuine/aknskinsrv/build_aknskinsrv.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/aknskinsrv
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
SKINS = UIRES / "skins" / "AknSkins"
CLASSICUI = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
OSSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
APPSUP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
AARCH = APPSUP / "appfw" / "apparchitecture"

GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
SCREENDRIVER = GRAPH / "graphicsdeviceinterface" / "screendriver"
WSERV = GRAPH / "windowing" / "windowserver"
ABCLIENT = OSSRV / "genericservices" / "activebackupclient"
CENREP = PDATA / "persistentstorage" / "centralrepository"

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (compile flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N provider blocks)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (variant/qemu_variant.h limit)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KExecutableImageUidValue, KImageDll,
)

# --- casefold include tree --------------------------------------------------
CASEFOLD_DIRS = {
    "": [
        SKINS / "srvinc", SKINS / "inc", SKINS / "src",
        UIRES / "uiresources_plat" / "extended_skins_api" / "inc",
        UIRES / "uiresources_pub" / "skins_api" / "inc",
        UIRES / "uiresources_plat" / "skins_image_attributes_api" / "inc",
        UIRES / "inc",
        UIRES / "uigraphics" / "AknIcon" / "inc",
        PORT / "genuine" / "avkon" / "inc",
        PORT / "genuine" / "uikon" / "inc",
        PORT / "genuine" / "uikon" / "imports" / "inc",
        PORT / "genuine" / "eikctl" / "imports" / "inc",
        # openfontconstants.h and the Graphics/ prefix copies live in the
        # gdi chunk's own tree (upstream gdi/inc lacks the Graphics/ prefix)
        PORT / "genuine" / "gdi" / "inc",
        PORT / "genuine" / "gdi" / "inc" / "graphics",
        PORT / "genuine" / "caappscanner" / "imports" / "inc",
        PORT / "genuine" / "homescreen" / "imports" / "inc",
        PORT / "genuine" / "centralrepo" / "inc",
        ABCLIENT / "inc",
        CENREP / "include",
        CENREP / "cenrepnotifierhandler" / "inc",
        PDATA / "persistentstorage" / "store" / "INC",
        OSSRV / "lowlevellibsandfws" / "apputils" / "inc",
        OSSRV / "genericservices" / "s60compatibilityheaders",
        OSSRV / "genericservices" / "s60compatibilityheaders" / "hwrm",
        AARCH / "inc", AARCH / "apparc", AARCH / "apgrfx", AARCH / "apfile",
        # coedef.h -> <graphics/cone/coedefkeys.h>: the cone component's
        # own Graphics/ prefix
        CLASSICUI / "lafagnosticuifoundation" / "cone" / "inc",
        # the genuine TFX transition-server ECOM API headers (tfxconfigparser.h)
        UIRES / "uiresources_plat" / "tfx_effect_setup_plugin_api" / "inc",
        UIRES / "uiresources_plat" / "tfx_server_controller_plugin_api" / "inc",
        WSERV / "inc", WSERV / "inc" / "graphics", WSERV / "inc" / "Graphics",
        GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
        EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
        IMPORTS / "inc",
    ],
    "connect": [
        PORT / "genuine" / "centralrepo" / "inc" / "connect",
        ABCLIENT / "inc",
        IMPORTS / "inc" / "connect",
    ],
    "caf": [IMPORTS / "inc" / "caf"],
    "graphics": [WSERV / "inc" / "graphics", WSERV / "inc" / "Graphics",
                 WSERV / "inc", PORT / "genuine" / "gdi" / "inc" / "graphics",
                 PORT / "genuine" / "gdi" / "inc",
                 GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc"],
    "graphics/gdi": [GDI / "inc", PORT / "genuine" / "gdi" / "inc"],
    "Graphics/gdi": [GDI / "inc", PORT / "genuine" / "gdi" / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "graphics/fbs": [FBS / "inc"],
    "graphics/fbs/include": [FBS / "inc"],
    # <bitgdi/bitgcextradata.h> and siblings keep the bitgdi component's own
    # include prefix, exactly as the epoc32/include layout had.
    "bitgdi": [BITGDI / "inc"],
    "bitgdi/bitgdi": [BITGDI / "inc"],
    "graphics/bitgdi/bitgdi": [BITGDI / "inc"],
    # coedef.h -> <graphics/cone/coedefkeys.h>: the cone component's own
    # Graphics/ prefix
    "graphics/cone": [CLASSICUI / "lafagnosticuifoundation" / "cone" / "inc"],
    # avkon.hrh -> uikon.hrh -> <uiklaf/private/pluginuid.hrh>: uiklaf/ is a
    # directory, which the flat tree cannot carry (same fix as
    # genuine/akngraphics/build_aknskins.py).
    "graphics/cone": [CLASSICUI / "lafagnosticuifoundation" / "cone" / "inc"],
    # gullogicalborder.h keeps the uigraphicsutils include prefix (the copy
    # genuine/avkon generated lives under genuine/uikon/inc)
    "graphics/uigraphicsutils": [PORT / "genuine" / "uikon" / "inc" /
                                 "graphics" / "uigraphicsutils"],
    "uikon": [CLASSICUI / "commonuisupport" / "uikon" / "coreinc",
              CLASSICUI / "commonuisupport" / "uikon" / "coresrc",
              CLASSICUI / "commonuisupport" / "uikon" / "srvinc",
              CLASSICUI / "commonuisupport" / "uikon" / "srvsrc"],
}

# The graphics chunk's substitute headers (fntstore.h, openfont.h) that fbs.h
# reaches; read-only reuse, AFTER this chunk's own imports/inc.
GFX_IMPORTS = PORT / "genuine" / "gdi" / "imports" / "inc"

# --- modules, one per MMP ---------------------------------------------------
SRVSRC = SKINS / "srvsrc"

AKNSKINSRV_SOURCES = [
    # AknSkinSrv.mmp SOURCE list, in MMP order.
    "AknsSrvClient.cpp",
    "AknsSkinChangeHandler.cpp",
    "AknsSrv.cpp",
    "AknsSrvScheduler.cpp",
    "AknsSrvSession.cpp",
    "AknsSrvSettings.cpp",
    "AknsItemDef.cpp",
    "AknsItemID.cpp",
    "AknsSrvSkinInformationPkg.cpp",
    "AknsSrvUtils.cpp",
    "AknsSrvFileBuffer.cpp",
    "AknsPkgID.cpp",
    "AknsSrvExclusion.cpp",
    "AknsSrvBitmapStore.cpp",
    "AknsSrvChunkMaintainer.cpp",
    "AknsSrvChunkMaintainer2.cpp",
    "AknsSrvChunkLookup.cpp",
    "aknssrvinstallobserver.cpp",
    "aknssrvwallpaperscaling.cpp",
    "tfxconfigparser.cpp",
    "aknssrvactivebackupdataclient.cpp",
    "aknssrvactivedataowner.cpp",
    "aknssrvwallpapertimer.cpp",
    "AknsDriveMaster.cpp",
    "aknssrviconconfigmap.cpp",
    "AknsSrvWallpaperCache.cpp",
]

# Genuine components compiled in (APMIME recipe): their genuine sources are in
# the workspace and they link nothing the image does not already bind.
COMPILED_IN_SOURCES = [
    # abclient.mmp: TARGET abclient.dll, euser.lib only.
    (ABCLIENT / "src", ["abclient.cpp", "abclientsession.cpp",
                        "abachandler.cpp", "panic.cpp"]),
    # cenrepnotifhandler group MMP: cenrepnotifyhandler.cpp, euser +
    # centralrepository only.
    (CENREP / "cenrepnotifierhandler" / "src", ["cenrepnotifyhandler.cpp"]),
]

MODULES = {
    "aknskinsrv": {
        "kind": "dll",
        # AknSkinSrv.mmp: TARGET aknskinsrv.dll, UID 0x1000008D 0x10005A35,
        # CAPABILITY CAP_GENERAL_DLL, deffile ../EABI/ -> AKNSKINSRVU.DEF.
        "uid2": 0x1000008D, "uid3": 0x10005A35,
        "def": SKINS / "EABI" / "AKNSKINSRVU.DEF",
        "def": SKINS / "EABI" / "AKNSKINSRVU.DEF",
        "srcsets": [(SRVSRC, AKNSKINSRV_SOURCES)] + COMPILED_IN_SOURCES,
        "incs": [SRVSRC,
                 # <uiklaf/private/pluginuid.hrh> (avkon.hrh chain) and the
                 # tfx transition-server ECOM API headers (tfxconfigparser.h).
                 PORT / "genuine" / "uikon" / "inc" / "uiklaf" / "private",
                 PORT / "genuine" / "uikon" / "inc" / "uiklaf" / "public",
                 UIRES / "uiresources_plat" / "tfx_effect_setup_plugin_api" / "inc",
                 UIRES / "uiresources_plat" / "tfx_server_controller_plugin_api" / "inc"],
        # -frtti: the genuine MMP builds with RTTI (the server uses runtime
        # type info through CAF/ICL interfaces); -fpermissive and
        # -Wno-narrowing are the same concessions as the sibling
        # genuine/akngraphics and genuine/eikalert builds.
        # RD_SLIDESHOW_WALLPAPER: a Nokia internal feature flag not defined
        # anywhere in this workspace, but the genuine EABI def proves the
        # EABI build had it ON (SetSlideSetWallpaper/DoWriteInifileL are in
        # the def/header under that guard).
        "defines": ["RD_SLIDESHOW_WALLPAPER"],
        "extra_flags": ["-frtti", "-fpermissive", "-Wno-narrowing"],
    },
    "aknskinsrvmain": {
        "kind": "exe",
        # AknSkinSrvMain.mmp: TARGET AknSkinSrv.exe, TARGETTYPE exe,
        # UID 0x1000008D 0x10207114, epocstacksize 0x5000,
        # epocheapsize 0x1000 0x1000000, no deffile.
        "uid2": 0x1000008D, "uid3": 0x10207114,
        "stack": 0x5000, "heap_min": 0x1000, "heap_max": 0x1000000,
        "def": None,
        "srcsets": [(SRVSRC, ["AknsSrvMain.cpp"])],
        "incs": [SRVSRC],
        "extra_flags": ["-fpermissive", "-Wno-narrowing"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  A provider's import block is bound
# from its genuine EABI .def ordinal order; an import resolves to a provider
# only when the provider's genuine image is resident in genuine/build/.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
    ("bafl", OSSRV / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("estor", PDATA / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("centralrepository", CENREP / "eabi" / "CENTRALREPOSITORYU.DEF"),
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" /
     "EComu.def"),
    ("apparc", AARCH / "eabi" / "APPARCU.DEF"),
    ("apfile", AARCH / "eabi" / "apfile_legacyu.def"),
    ("apgrfx", AARCH / "eabi" / "apgrfx_legacyu.def"),
    ("aplist", AARCH / "eabi" / "aplist_legacyu.def"),
    ("apserv", AARCH / "eabi" / "apserv_legacyu.def"),
    ("avkon", CLASSICUI / "uifw" / "AvKon" / "EABI" / "AVKONU.def"),
    ("aknicon", UIRES / "uigraphics" / "AknIcon" / "EABI" / "AknIconU.DEF"),
    ("aknskins", SKINS / "EABI" / "AKNSKINSU.DEF"),
]

# Providers whose fewest symbols (1-2 each) are demoted to zero-returning
# port stubs to stay within the loader's KE32MaxImportDlls=9 import-block
# cap.  Each provider's genuine image is still resident, so the stubs are
# only a binding-fidelity cost, recorded in obj/aknskinsrv_stubs.json.
STUB_PROVIDERS = ("hal", "gdi", "avkon", "aknicon")

# AKNSKINSRV's own def, so AKNSKINSRVMAIN can bind aknskinsrv imports once
# the DLL built by this script is resident.
AKNSKINSRV_DEF = SKINS / "EABI" / "AKNSKINSRVU.DEF"

# Export slots the .def lists that this toolchain does not emit: with the
# sibling builds' concession set some typeinfo/vtable slots have no source
# (vtables whose key function lives in another image).  Trapping keeps every
# later ordinal positionally correct; calling one panics with its .def ordinal.
TRAP_PREFIXES = (
    "_ZTI", "_ZTS",               # typeinfo objects
    "_ZTV",                       # vtables
    "_ZTh", "_ZTv",               # virtual / non-virtual thunk tables
)


def trappable(symbol):
    return symbol.startswith(TRAP_PREFIXES)


def euser_ordinals():
    """name -> 1-based EUSER ordinal, from the genuine EABI/gcc def.  The
    staged genuine EUSER.DLL is not under genuine/build/, so EUSER imports
    are bound without the residency check (eikalert recipe)."""
    return {n: o for o, n in gb.parse_def(
        EKA / "bx86gcc" / "euseru.def")}


def provider_exports():
    """[(key, {mangled name: 1-based ordinal})] for every importable provider."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        tables.append((key, {name: ordinal
                             for ordinal, name in gb.parse_def(deff)}))
    return tables


# --- shell helpers -----------------------------------------------------------
def run(*args, **kw):
    # The harness exports LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus; strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout + r.stderr)
    return r


def build_include_tree():
    """Recreate the epoc32/include layout as an exact-case + alias symlink
    tree, then scan this chunk's sources for every #include spelling used."""
    (IMPORTS / "inc").mkdir(parents=True, exist_ok=True)
    # Pin this chunk's extended driveinfo substitute FIRST, so it claims the
    # <driveinfo.h> slot ahead of the homescreen/caappscanner substitutes the
    # casefold loop would otherwise link (those lack GetDriveStatus and
    # EDefaultPhoneMemory, which the genuine AknsDriveMaster.cpp uses).
    pinned = IMPORTS / "inc" / "driveinfo.h"
    slot = INC_GEN / "driveinfo.h"
    if pinned.exists():
        if slot.is_symlink() and slot.resolve() != pinned.resolve():
            slot.unlink()      # stale casefold alias (homescreen substitute)
        if not slot.exists() and not slot.is_symlink():
            slot.symlink_to(pinned.resolve())
    (IMPORTS / "inc").mkdir(parents=True, exist_ok=True)
    all_sources = []
    for mod in MODULES.values():
        for base, names in mod["srcsets"]:
            all_sources += [base / n for n in names]
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if srcdir.is_dir():
                for f in srcdir.iterdir():
                    if f.is_file():
                        files.append(f)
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
        # exact-case aliases for every #include spelling the sources use
        byfold = {}
        for f in files:
            if (d / f.name).is_file() or (d / f.name).is_symlink():
                byfold.setdefault(f.name.lower(), d / f.name)
        scan = list(files) + [s for s in all_sources if s.exists()]
        for f in scan:
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            for m in re.finditer(r'#\s*include\s+[<"]([^<">]+)[>"]', text):
                inc_name = m.group(1)
                if "/" in inc_name or (d / inc_name).exists():
                    continue
                link = byfold.get(inc_name.lower())
                if link is not None:
                    alias = d / inc_name
                    if not alias.exists() and not alias.is_symlink():
                        alias.symlink_to(link.resolve())
    for src_dir in (PORT / "genuine" / "avkon" / "obj", OBJ):
        if not src_dir.is_dir():
            continue
        for f in src_dir.iterdir():
            if f.is_file() and f.suffix.lower() in (".rsg", ".mbg"):
                for alias in (f.name, f.name.lower()):
                    link = INC_GEN / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())


def compile_one(src, obj, incs, defines, flags):
    if src.suffix in (".S", ".s"):
        r = run("gcc", "-m32", "-c", str(src), "-o", str(obj))
    else:
        cmd = [gb.compiler_for(src)] + flags
        cmd += [f"-I{i}" for i in incs if i]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
        r = run(*cmd)
    if r.returncode:
        raise SystemExit(f"compile failed: {src}")
    return obj


def nm_set(*args):
    r = run("nm", *args)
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


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    r = run("gcc", "-m32", "-c", str(path), "-o", str(obj))
    if r.returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


DLL_ENTRY_STUB = """
/* Generated by build_aknskinsrv.py: DLL entry stub.  The genuine
   aknskinsrv.dll is a resident DLL: its work is done on demand through its
   exports and the server thread is entered through CAknsSrv::ThreadStart
   (EABI ordinal 110). */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_aknskinsrv.py: PE2 import thunks (one per import slot). */
.section .text
"""


def stub_body(module, symbols):
    """Zero-returning port stubs for `symbols` (generated, imports/ only)."""
    body = [
        f"/* Generated by build_aknskinsrv.py: zero-returning port stubs for "
        f"{module}: symbols the genuine sources call but whose genuine "
        f"provider image is not resident in genuine/build/ (drmhelper, "
        f"DRMRights, caf, ImageConversion, BitmapTransforms, SvgEngine, "
        f"IclExtJpegApi, xmlframework, sbeclient, PlatformEnv, "
        f"disknotifyhandler, platformver).  Manifest: "
        f"obj/{module}_stubs.json. */\n.section .text\n",
    ]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    # E32MissingExportTrap itself is imports/port_shims.cpp (User::Panic with
    # the ordinal): emitting it here too would make the link ambiguous.
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def module_sources(mod):
    sources = []
    for base, names in mod["srcsets"]:
        sources += [base / n for n in names]
    if mod["kind"] == "dll":
        sources += sorted(IMPORTS.glob("*.cpp"))
    else:
        sources += [IMPORTS / "aknskinsrvmain_glue.cpp"]
    return sources


def link_and_pack(name, mod, objs, imports, stubs):
    kind = mod["kind"]
    extra_objs = []

    # -- exports (DLL only) ----------------------------------------------------
    if mod["def"]:
        exports = gb.parse_def(mod["def"])
        defined = nm_set("--defined-only", *[str(o) for o in objs])
        traps, fatal = [], []
        for ordinal, exp in exports:
            if exp in defined:
                continue
            (traps if trappable(exp) else fatal).append((ordinal, exp))
        if fatal:
            raise SystemExit(f"[{name}] exports with no source and no trap "
                             f"policy: {[(o, n) for o, n in fatal][:6]}")
        if traps:
            body = ["/* Generated by build_aknskinsrv.py: unimplemented genuine "
                    "export slots (trapped per TRAP_PREFIXES policy). */\n"
                    ".section .text\n"]
            for ordinal, exp in traps:
                body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                            f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                            f".size {exp}, .-{exp}\n")
            body.append('.section .note.GNU-stack,"",@progbits\n')
            extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
            print(f"[{name}] {len(traps)} export slots trapped "
                  f"(no source in tree)")
        (OBJ / f"{name}_traps.json").write_text(json.dumps(
            {"module": name,
             "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
            indent=1) + "\n")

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

    if kind == "dll":
        entry_obj = write_asm(OBJ / f"{name}_entry.S", DLL_ENTRY_STUB)
    else:
        # The port's EXE startup: user/start.S (_start -> call app_main ->
        # call process_exit) + user/runtime.c (process_exit and the executive
        # wrappers).  app_main itself is this chunk's port glue
        # (imports/aknskinsrvmain_glue.cpp), already compiled as a source.
        entry_objs = []
        for src in (PORT / "user" / "start.S", PORT / "user" / "runtime.c"):
            print(f"[{name}] compile port startup {src.name}", flush=True)
            entry_objs.append(compile_one(src, OBJ / f"{name}_port_{src.stem}.o",
                                          [], [], gb.COMPILE_FLAGS))
        extra_objs = entry_objs + extra_objs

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
    # variant/qemu_variant.h KE32MaxImportDlls -- checked here so a new
    # provider fails with the reason and the block list, not with pack_multi's
    # bare "count out of range".
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise SystemExit(
            f"[{name}] {len(blocks)} provider blocks "
            f"({', '.join(k for k, _ in blocks)}) exceed the loader's "
            f"KE32MaxImportDlls={K_MAX_IMPORT_DLLS}; move a provider's "
            f"fewest symbols to genuine/aknskinsrv/imports/")
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    script = HERE / ("link_dll_aknskinsrv.ld" if kind == "dll"
                     else "link_exe_aknskinsrvmain.ld")
    all_objs = ([entry_obj] if kind == "dll" else []) + objs + \
        [thunk_obj] + extra_objs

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

    # -- final link ----------------------------------------------------------
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    if kind == "dll":
        struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                         mod["uid3"],
                         uid_checksum(KDynamicLibraryUidValue, mod["uid2"],
                                      mod["uid3"]))
    else:
        struct.pack_into("<4I", blob, 0, KExecutableImageUidValue,
                         mod["uid2"], mod["uid3"],
                         uid_checksum(KExecutableImageUidValue, mod["uid2"],
                                      mod["uid3"]))

    code_off, = struct.unpack_from("<I", blob, 100)
    if kind == "dll":
        flags_v, = struct.unpack_from("<I", blob, 44)
        struct.pack_into("<I", blob, 44, flags_v | KImageDll)
        export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
        targets = []
        for ordinal, exp in exports:
            # trapped slots are also defined (by the trap stub), so this
            # handles both real and trapped exports uniformly
            if exp not in symbols:
                raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF "
                                 f"symbol missing from final link")
            target = symbols[exp][0] - CODE_BASE
            if not 0 <= target < iat_start:
                raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
            targets.append(target)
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
        print(f"[{name}] imports={len(imports)} exports={len(targets)} "
              f"iat={iat_start:#x}")
    else:
        # EXE: no export directory; stamp the MMP's epocstacksize/epocheapsize
        # (pack_multi hardcodes 8192/4096/1048576).
        entry, = struct.unpack_from("<I", (OBJ / f"{name}.elf").read_bytes(), 24)
        if symbols.get("_start", (None, 0))[0] != entry:
            raise SystemExit(f"[{name}] ELF entry {entry:#x} is not _start")
        struct.pack_into("<3i", blob, 56, mod["heap_min"], mod["heap_max"],
                         mod["stack"])
        print(f"[{name}] imports={len(imports)} exports=0 (EXE) "
              f"stack={mod['stack']:#x} heap={mod['heap_min']:#x}.."
              f"{mod['heap_max']:#x} iat={iat_start:#x}")
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / (f"{name.upper()}.DLL" if kind == "dll"
                 else f"{name.upper()}.EXE")
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes)")
    return out


def build_module(name, mod, compile_only=False):
    incs = [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
           [IMPORTS / "inc"]
    if GFX_IMPORTS.is_dir():
        incs.append(GFX_IMPORTS)
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    flags = list(gb.COMPILE_FLAGS) + list(mod.get("extra_flags", []))
    sources = module_sources(mod)
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, defines, flags))

    undef = nm_set("-u", *[str(o) for o in objs]) - \
        nm_set("--defined-only", *[str(o) for o in objs]) - {"__divdi3"}
    euser = euser_ordinals()
    providers = provider_exports()
    if mod["kind"] == "exe":
        # AKNSKINSRVMAIN links the skin server body: bind its imports from
        # this script's own AKNSKINSRV.DLL (EABI/AKNSKINSRVU.DEF ordinals).
        providers.append(("aknskinsrv",
                          {n: o for o, n in gb.parse_def(AKNSKINSRV_DEF)}))
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in euser:
            imports.append((sym, "euser", euser[sym]))
            continue
        for key, table in providers:
            if key in STUB_PROVIDERS:
                continue
            if key != name and sym in table and \
                    (OUT / f"{key.upper()}.DLL").exists():
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], 999), i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(unknown)}")
    for s in unknown[:40]:
        print(f"    stub {s}")
    if len(unknown) > 40:
        print(f"    ... and {len(unknown) - 40} more")
    (OBJ / f"{name}_unknown.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(unknown)}, indent=1) + "\n")
    if compile_only:
        return None
    # An EXE's dependencies must be fully covered: the only undefined symbols
    # a launcher has should bind its providers.
    if mod["kind"] == "exe" and unknown:
        raise SystemExit(f"[{name}] undefined symbols with no genuine "
                         f"provider and no manual stub: {unknown[:8]}")
    return link_and_pack(name, mod, objs, imports, unknown)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default all)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report stub symbols only")
    args = ap.parse_args()

    modules = args.module or ["aknskinsrv", "aknskinsrvmain"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    built, failed = [], []
    for name in modules:
        try:
            out = build_module(name, MODULES[name], args.compile_only)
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
