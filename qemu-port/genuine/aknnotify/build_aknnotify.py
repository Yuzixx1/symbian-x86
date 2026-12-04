#!/usr/bin/env python3
"""build_aknnotify.py -- build the GENUINE AKNNOTIFY.DLL as PE2 E32.

Sources are the unmodified files named by the real MMP in
upstream-symbian/oss.FCL.sf.mw.classicui (read-only, never written):

  uifw/AvKon/notifsrc/aknNotify.mmp
      TARGET AknNotify.DLL, TARGETTYPE dll, UID 0x1000008D 0x010f9a43,
      CAPABILITY CAP_GENERAL_DLL, SOURCEPATH ../notifsrc, 16 sources,
      DEFFILE AknNotify.DEF  (EABI form: EABI/AknNotifyU.DEF, 152
      Itanium-mangled NONAME exports)
  -> AKNNOTIFY.DLL, the S60 global-notification / soft-notifier library
     (CAknGlobalNote, CAknGlobalListQuery, CAknGlobalMsgQuery,
     CAknGlobalConfirmationQuery, CAknGlobalProgressDialog,
     CAknGlobalListMsgQuery, CAknPopupNotify, CAknSignalNotify,
     CAknBatteryNotify, CAknSmallIndicator, CAknIncallBubble,
     CAknSoftNotifier, CAknSDData) used by AVKON and the homescreen.
     AVKON.DLL does NOT compile these sources (genuine/avkon only includes
     the notifier API headers), so this chunk owns the genuine build.

Conventions are the proven genuine-source pipeline: tools/genuine_build.py
flags/defines, a generated casefold include tree, positional genuine EABI
export tables (typeinfo/vtable slots trapped), PE2 packing with one import
block per resident provider via genuine/pack_multi.py, e32read.py validation.
The MMP's LIBRARY line is euser, estor, gfxtrans; akntransitionutils.lib is
guarded by RD_UI_TRANSITION_EFFECTS_POPUPS (not defined here, matching the
reference abld macro set used by genuine/avkon).  Every other symbol the
sources need binds from a resident genuine image in genuine/build/; symbols
with no resident provider (gfxtrans, akntransitionutils, eiksrv bits, ...)
become zero-returning stubs ONLY here, under genuine/aknnotify/imports/,
recorded in obj/aknnotify_stubs.json -- nothing is invented, absent
providers are reported by tools/r1_genuine_aknnotify_test.py.

Usage (from qemu-port/):
  python3 genuine/aknnotify/build_aknnotify.py
  python3 genuine/aknnotify/build_aknnotify.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/aknnotify
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402
import pack_multi                     # noqa: E402
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS  # noqa: E402
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
AVKON = UP / "uifw" / "AvKon"
NOTIFSRC = AVKON / "notifsrc"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
WSERV = GRAPH / "windowing" / "windowserver"
OSSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
APPSUP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
AARCH = APPSUP / "appfw" / "apparchitecture"
VWS = APPSUP / "appfw" / "viewserver"
UIKON = UP / "commonuisupport" / "uikon"
PLAT = UP / "classicui_plat"
STORE = PDATA / "persistentstorage" / "store"
TEXTANDLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
TXTLOC = TEXTANDLOC / "textrendering"
TEXTHANDLING = TXTLOC / "texthandling" / "inc"
TEXTFORMATTING = TXTLOC / "textformatting" / "inc"
FONTSTORE = TEXTANDLOC / "fontservices" / "fontstore" / "inc"
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

CODE_BASE = gb.CODE_BASE                # 0x400000
IAT_ALIGN = 16

MODULE = {
    "name": "aknnotify",
    # aknNotify.mmp: TARGET AknNotify.DLL, UID 0x1000008D 0x010f9a43,
    # CAPABILITY CAP_GENERAL_DLL, DEFFILE AknNotify.DEF.
    "uid2": 0x1000008D, "uid3": 0x010f9a43,
    "def": AVKON / "EABI" / "AknNotifyU.DEF",
    "mmp": NOTIFSRC / "aknNotify.mmp",
    # SOURCE list in MMP order.
    "sources": [
        "aknNotify.cpp",
        "AknPopupNotify.cpp",
        "AknSignalNotify.cpp",
        "AknBatteryNotify.cpp",
        "AknSmallIndicator.cpp",
        "AknGlobalNote.cpp",
        "AknGlobalListQuery.cpp",
        "AknSoftNotifier.cpp",
        "AknIncallBubbleNotify.cpp",
        "aknglobalmsgquery.cpp",
        "aknglobalconfirmationquery.cpp",
        "aknglobalprogressdialog.cpp",
        "AknSignalNotifyAddition.cpp",
        "AknGlobalListMsgQuery.cpp",
        "AknSDData.cpp",
        "akntrace.cpp",
    ],
}

# The MMP's USERINCLUDEs (../notifsrc . ../notifinc ../../inc ../../../inc,
# /sf/mw/classicui/classicui_plat/extended_notifiers_api/inc,
# /sf/mw/classicui/classicui_plat/notifiers_api/inc) plus the MW layer
# systeminclude set the sources actually reach (AknCapServerDefs.h,
# AknPanic.h, SecondaryDisplay/, AknTransEffect.h, akntransitionutils.h,
# apaserverapp.h, vwsdefpartner.h, EikServerApp.h, uiklaf/private, s32mem.h).
def _plat_dirs(pkg):
    """Every classicui_plat/<layer>/inc, i.e. the MW_LAYER_SYSTEMINCLUDE set
    the MMP's platform_paths.hrh macro expands to.  Not every layer ends in
    _api (e.g. uikon_core_controls/inc carries EIKBTGRP.H), so include them
    all; they are appended at low priority and only fill missing headers."""
    return sorted(p for p in PLAT.glob("*/inc") if p.is_dir())


def _plate_dirs(pkg, layer):
    """Every <pkg>/<layer>/.../inc plate include dir (one or two group
    levels deep, e.g. uiresources_pub/font_definition_api/inc)."""
    return sorted(p for p in (pkg / layer).glob("**/inc") if p.is_dir())


CASEFOLD_DIRS = {
    "": [
        NOTIFSRC, NOTIFSRC,                     # MMP SOURCEPATH + "USERINCLUDE ."
        AVKON / "notifinc", AVKON / "inc", UP / "inc", UP / "uifw" / "inc",
        # Genuine store/etext headers MUST precede genuine/uikon/inc: the
        # uikon generated tree carries port stubs for s32mem.h (-> the gdi
        # substitute, no RBufWriteStream) and txtfrmat.h (-> a TCharFormat-
        # only stub, no CParaFormat).  The notifsrc chain needs the genuine
        # ones for gulalign.h and AknGlobalNote.cpp.
        STORE / "INC",                          # S32MEM.H (RBufWriteStream)
        TEXTHANDLING, TEXTFORMATTING, FONTSTORE,  # TXTFRMAT.H (CParaFormat)
        PLAT / "extended_notifiers_api" / "inc",
        PLAT / "notifiers_api" / "inc",
        AARCH / "inc", VWS / "inc",
        OSSRV / "lowlevellibsandfws" / "apputils" / "inc",   # barsc.h (bafl)
        OSSRV / "genericservices" / "mimerecognitionfw" / "inc",  # apmstd.h
        UIRES / "layouts" / "cdl" / "inc",                # CdlDef.h
        UIRES / "layouts" / "cdl" / "CdlEngine" / "inc",
        UIRES / "layouts" / "aknlayout2" / "generated_inc",  # aknlayout.cdl.*
        UIRES / "layouts" / "aknlayout2" / "generated",
        PDATA / "persistentstorage" / "centralrepository" /
        "cenrepnotifierhandler" / "inc",                # cenrepnotifyhandler.h
        UIKON / "coreinc", UIKON / "srcinc",
        PORT / "genuine" / "uikon" / "inc",
        PORT / "genuine" / "uikon" / "inc" / "uiklaf" / "private",
        EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
        IMPORTS / "inc",
    ],
    "gfxtranseffect": [
        UP / "lafagnosticuifoundation" / "graphicseffects" / "inc",
    ],
    # Slashed include prefixes the genuine etext/store/AVKON header chains
    # use (same casefold mirrors as genuine/eikdlg and genuine/eikalert).
    "ecom": [OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc",
             IMPORTS / "inc"],
    "centralrepository": [PDATA / "persistentstorage" / "centralrepository" /
                          "include", IMPORTS / "inc"],
    "aknlayout2": [UIRES / "layouts" / "aknlayout2" / "generated_inc",
                   IMPORTS / "inc"],
    "cdl": [UIRES / "layouts" / "cdl" / "CdlEngine" / "inc", IMPORTS / "inc"],
    "mda/client": [IMPORTS / "inc"],
    "SecondaryDisplay": [
        PLAT / "avkon_secondary_display_api" / "inc" / "SecondaryDisplay",
    ],
    # <uikon/eikscchange.h> (pulled in via AknNotifyStd.h -> eiknotapi.h)
    # keeps the uikon component's own include prefix; uiklaf/private is a
    # directory, which the flat casefold tree cannot carry (same fix as
    # genuine/aknskinsrv/build_aknskinsrv.py).
    "uiklaf/private": [UP / "commonuisupport" / "uilaf" / "inc"],
    "uikon": [UIKON / "srvinc", UIKON / "coreinc",
              PORT / "genuine" / "uikon" / "inc"],
    # <graphics/gdi/glyphsample.h>: the graphics component's own prefix,
    # served by the genuine/gdi tree's Graphics/ copies (gdi.h -> fntstore.h
    # -> w32std.h -> coemain.h -> akntransitionutils.h).
    "graphics/gdi": [PORT / "genuine" / "gdi" / "inc" / "graphics" / "gdi",
                     GDI / "inc"],
    "graphics": [PORT / "genuine" / "gdi" / "inc" / "graphics",
                 PORT / "genuine" / "gdi" / "inc",
                 # <graphics/windowserverconstants.h>: the windowserver's
                 # Graphics/ prefix copies (w32std.h chain).
                 WSERV / "inc", WSERV / "inc" / "graphics",
                 WSERV / "inc" / "Graphics"],
    # <bitgdi/bitgcextradata.h> keeps the bitgdi component's own prefix
    # (bitstd.h -> w32std.h chain, same as genuine/aknskinsrv).
    # <graphics/uigraphicsutils/gullogicalborder.h>: the uigraphicsutils
    # prefix, generated copy in the genuine/uikon tree (same as
    # genuine/aknskinsrv/build_aknskinsrv.py).
    "graphics/uigraphicsutils": [PORT / "genuine" / "uikon" / "inc" /
                                 "graphics" / "uigraphicsutils"],
    # coemain.h -> <graphics/cone/coescheduler.h>: the cone component's own
    # Graphics/ prefix (same as genuine/aknskinsrv).
    "graphics/cone": [UP / "lafagnosticuifoundation" / "cone" / "inc"],
    "bitgdi": [BITGDI / "inc"],
}

CASEFOLD_DIRS[""] += _plat_dirs(UP)
# avkon.hrh (ui_framework_definitions_api) includes <AknFontCategory.hrh>,
# which lives in uiresources' plate tree.
CASEFOLD_DIRS[""] += _plate_dirs(
    REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources", "uiresources_plat")
CASEFOLD_DIRS[""] += _plate_dirs(
    REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources", "uiresources_pub")

# Resident genuine images in genuine/build/ that AKNNOTIFY.DLL may import
# from, in block order.  A provider binds only when its image exists; the
# rest of the undefined set becomes stubs under imports/.  EUSER is handled
# separately (genuine EUSER.DLL is the port's staged image at qemu-port/).
PROVIDER_DEFS = [
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("estor", STORE / "eabi" / "estor3.def"),
    ("bafl", OSSRV / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
    ("centralrepository", PDATA / "persistentstorage" / "centralrepository" /
     "eabi" / "CENTRALREPOSITORYU.DEF"),
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" /
     "EComu.def"),
    ("apparc", AARCH / "eabi" / "APPARCU.DEF"),
    ("apfile", AARCH / "eabi" / "apfile_legacyu.def"),
    ("apgrfx", AARCH / "eabi" / "apgrfx_legacyu.def"),
    ("apserv", AARCH / "eabi" / "apserv_legacyu.def"),
    ("cone", UP / "lafagnosticuifoundation" / "cone" / "eabi" / "CONEU.DEF"),
    ("eikcore", UIKON / "eabi" / "EIKCOREU.DEF"),
    ("eiksrv", UIKON / "eabi" / "EIKSRVU.DEF"),
    ("eiksrvc", UIKON / "eabi" / "EIKSRVCU.DEF"),
    ("eikctl", UP / "uifw" / "eikctl" / "EABI" / "EIKCTLU.DEF"),
    ("eikcoctl", UP / "uifw" / "EikStd" / "EABI" / "EIKCOCTLU.DEF"),
    ("eikdlg", UP / "uifw" / "EikStd" / "EABI" / "EIKDLGU.DEF"),
    ("eikcdlg", UP / "uifw" / "EikStd" / "EABI" / "EIKCDLGU.DEF"),
    ("eikalert", UP / "uifw" / "EikStd" / "EABI" / "EikalertU.DEF"),
    ("aknnotify", AVKON / "EABI" / "AknNotifyU.DEF"),
]

# Export slots the .def lists that this toolchain does not emit: with
# -fno-rtti the typeinfo objects have no source, and vtables whose key
# function lives in another image are absent too.  Trapping keeps every
# later ordinal positionally correct; calling one panics with its ordinal.
TRAP_PREFIXES = ("_ZTI", "_ZTS", "_ZTV", "_ZTh", "_ZTv")


def trappable(symbol):
    return symbol.startswith(TRAP_PREFIXES)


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
    tree from CASEFOLD_DIRS, then add an exact-case alias for every
    #include spelling the notifsrc sources use.  Rebuilt from scratch every
    run so entries removed from CASEFOLD_DIRS cannot linger (first-run
    symlinks used to win over later list corrections)."""
    if INC_GEN.exists():
        for p in sorted(INC_GEN.rglob("*"), reverse=True):
            p.unlink() if p.is_file() or p.is_symlink() else None
            if p.is_dir() and not any(p.iterdir()):
                p.rmdir()
    (IMPORTS / "inc").mkdir(parents=True, exist_ok=True)
    all_sources = [NOTIFSRC / n for n in MODULE["sources"]]
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        files = []
        seen = set()
        for srcdir in dirs:
            if srcdir.is_dir():
                for f in srcdir.iterdir():
                    if f.is_file() and f.resolve() not in seen:
                        seen.add(f.resolve())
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
        for f in list(files) + all_sources:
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
    # AVKON's build generates the compile-time resource headers (.rsg) and
    # bitmap-id enums (.mbg) from the genuine .rss/.bmp sources; reuse those
    # generated bytes read-only, mirrored into this chunk's tree (same recipe
    # as genuine/eikalert, genuine/eikdlg and genuine/aknskinsrv).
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
        cmd = ["g++"] + flags
        cmd += [f"-I{i}" for i in incs]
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


def euser_ordinals():
    """name -> 1-based EUSER ordinal, from the genuine EABI/gcc def."""
    table = {}
    for ordinal, name in gb.parse_def(EKA / "bx86gcc" / "euseru.def"):
        table.setdefault(name, ordinal)
    return table


DLL_ENTRY_STUB = """
/* Generated by build_aknnotify.py: DLL entry stub.  The genuine
   aknnotify.dll is a resident notifier library: its work is done on demand
   through its exports (the CAknGlobal* session classes open RNotifier
   sessions into the cap server / notifier framework). */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_aknnotify.py: PE2 import thunks (one per import slot). */
.section .text
"""


def stub_body(symbols):
    """Zero-returning port stubs for `symbols` (generated, imports/ only)."""
    body = [
        "/* Generated by build_aknnotify.py: zero-returning port stubs for "
        "aknnotify: symbols the genuine notifsrc sources call but whose "
        "genuine provider image is not resident in genuine/build/ (gfxtrans, "
        "akntransitionutils, ... -- see obj/aknnotify_stubs.json and "
        "tools/r1_genuine_aknnotify_test.py). */\n.section .text\n",
    ]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    body.append(".globl E32MissingExportTrap\n"
                ".type E32MissingExportTrap, @function\n"
                "E32MissingExportTrap:\n"
                "    int3\n"
                "9:  jmp 9b\n"
                ".size E32MissingExportTrap, .-E32MissingExportTrap\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def module_sources():
    sources = [NOTIFSRC / n for n in MODULE["sources"]]
    sources += sorted(IMPORTS.glob("*.cpp"))
    return sources


def link_and_pack(objs, imports, stubs):
    name = MODULE["name"]

    # -- exports ---------------------------------------------------------------
    exports = gb.parse_def(MODULE["def"])
    defined = nm_set("--defined-only", *[str(o) for o in objs])
    traps, fatal = [], []
    for ordinal, exp in exports:
        if exp in defined:
            continue
        (traps if trappable(exp) else fatal).append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap "
                         f"policy: {[(o, n) for o, n in fatal][:8]}")
    extra_objs = []
    if traps:
        body = ["/* Generated by build_aknnotify.py: unimplemented genuine "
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

    if stubs:
        stubs_file = IMPORTS / f"{name}_stubs.S"
        stubs_file.write_text(stub_body(sorted(stubs)))
        extra_objs.append(write_asm(stubs_file, stubs_file.read_text()))
    elif (IMPORTS / f"{name}_stubs.S").exists():
        (IMPORTS / f"{name}_stubs.S").unlink()   # stale from an earlier build
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")

    # Export directory pad: the loader patches ordinal slots at this base
    # (same convention as every other genuine PE2 chunk).
    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = write_asm(pad, pad.read_text())

    entry_obj = write_asm(OBJ / f"{name}_entry.S", DLL_ENTRY_STUB)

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
            f"fewest symbols to genuine/aknnotify/imports/")
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    # The genuine notifsrc objects carry C++ static-initialisation arrays;
    # the shared link script has no .init_array rule, so ld emits an orphan
    # SHF_ALLOC section which pack_multi rejects.  E32 DLLs have no host C++
    # runtime to run those constructors, so discard the arrays locally (the
    # shared script stays untouched for the other genuine chunks).
    script_src = (PORT / "genuine" / "link_dll.ld").read_text()
    script_src = script_src.replace(
        "*(.gcc_except_table*) }",
        "*(.gcc_except_table*) *(.init_array*) *(.ctors*) *(.dtors*) }")
    script = OBJ / f"{name}_link.ld"
    script.write_text(script_src)
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj] + extra_objs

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
                                     uid3=MODULE["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue,
                     MODULE["uid2"], MODULE["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, MODULE["uid2"],
                                  MODULE["uid3"]))
    flags_v, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags_v | KImageDll)

    code_off, = struct.unpack_from("<I", blob, 100)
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
    struct.pack_into("<3i", blob, 56, 4096, 1048576, 8192)
    print(f"[{name}] imports={len(imports)} exports={len(targets)} "
          f"iat={iat_start:#x}")
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / "AKNNOTIFY.DLL"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes)")
    return out


def build(compile_only=False):
    name = MODULE["name"]
    incs = [INC_GEN, NOTIFSRC] + list(gb.GENUINE_INCLUDES) + \
        [IMPORTS / "inc"]
    # -fno-rtti comes from gb.COMPILE_FLAGS; -fpermissive and -Wno-narrowing
    # are the same concessions as the sibling genuine/eikalert and
    # genuine/aknskinsrv builds (genuine headers, modern gcc).
    # The genuine platform EIKSECED.H/Aknnumseced.H in the notifsrc include
    # chain derive from Cone's FEP interfaces, which the in-tree COEINPUT.H
    # only forward declares.  Force the declaration-only substitute in first
    # (same prefix-include recipe as genuine/eikctl/build_eikctl.py).
    prefix = OBJ / f"{name}_prefix.h"
    prefix.write_text(
        "// Generated by build_aknnotify.py: declaration-only FEP interfaces\n"
        "// the genuine editor headers in the notifsrc chain derive from.\n"
        "#include <coeaip.h>\n")
    flags = list(gb.COMPILE_FLAGS) + ["-fpermissive", "-Wno-narrowing",
                                      "-include", str(prefix)]
    sources = module_sources()
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, list(gb.GENUINE_DEFINES),
                                flags))

    undef = nm_set("-u", *[str(o) for o in objs]) - \
        nm_set("--defined-only", *[str(o) for o in objs]) - {"__divdi3"}
    euser = euser_ordinals()
    providers = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        providers.append((key, {n: o for o, n in gb.parse_def(deff)}))
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in euser and (PORT / "EUSER.DLL").exists():
            imports.append((sym, "euser", euser[sym]))
            continue
        for key, table in providers:
            if key != name and sym in table and \
                    (OUT / f"{key.upper()}.DLL").exists():
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], 999), i[0]))
    # The port loader caps PE2 import blocks at K_MAX_IMPORT_DLLS (9).  If
    # more providers are resident than the limit allows, keep "euser" plus
    # the providers with the most bound symbols; demote the rest to stubs.
    # Ordinal positions in the image's export table are unaffected either way.
    counts = Counter(p for _, p, _ in imports)
    if len(counts) > K_MAX_IMPORT_DLLS:
        keep = {"euser"} | {p for p, _ in counts.most_common(
            K_MAX_IMPORT_DLLS - 1)}
        demoted = [imp for imp in imports if imp[1] not in keep]
        imports = [imp for imp in imports if imp[1] in keep]
        for p, n in sorted(Counter(imp[1] for imp in demoted).items()):
            print(f"[{name}] import-block limit {K_MAX_IMPORT_DLLS}: "
                  f"demoting provider {p} ({n} imports) to stubs")
        unknown = sorted(set(unknown) | {imp[0] for imp in demoted})
    if sum(count for _, count in
           ((p, sum(1 for _, q, _ in imports if q == p)) for p, _ in blocks_of(imports))) \
            > K_MAX_IMPORT_SLOTS:
        raise SystemExit(f"[{name}] more than {K_MAX_IMPORT_SLOTS} import "
                         f"slots (loader limit)")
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
    return link_and_pack(objs, imports, unknown)


def blocks_of(imports):
    blocks = []
    for _, provider, _ in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(0)
    return blocks


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report stub symbols only")
    args = ap.parse_args()

    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    out = build(args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"e32read rejected {out}")
        print("[aknnotify] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
