#!/usr/bin/env python3
"""build_eikdlg.py -- build the GENUINE S60 dialog DLLs as PE2 E32 images.

Two images, compiled from the unmodified upstream MMP source sets (read-only):

  EIKDLG.MMP  (uifw/EikStd/dlgsrc)   -> EIKDLG.DLL  UID 0x1000008D/0x10004898
                                      13 sources from ../dlgsrc, exports from
                                      EABI/EIKDLGU.DEF
  EIKCDLG.MMP (uifw/EikStd/cdlgsrc)  -> EIKCDLG.DLL UID 0x1000008D/0x10004890
                                       5 sources from ../cdlgsrc, exports from
                                       EABI/EIKCDLGU.DEF

These are the genuine S60 dialog libraries AVKON/EIKON extend.  Conventions
are the proven genuine-source pipeline (tools/genuine_build.py +
genuine/aplist/build_aplist.py + the eikctl/avkon casefold/imports/two-pass-
link recipe): casefold include tree, g++ with gb.GENUINE_DEFINES/COMPILE_FLAGS,
positional genuine EABI export tables, PE2 packing with one import block per
resident provider via pack_multi.pack(), and e32read.py validation.  Libraries
named by the MMPs whose genuine image is not resident in genuine/build/ become
zero-returning port stubs whose source and manifest live ONLY under
genuine/eikdlg/imports/ and obj/.  EIKCDLG's compile-time resource header
(eikcdlg.rsg) is generated with the host rcomp from its genuine Eikcdlg.rss
into this chunk's obj/ only.

Usage (from qemu-port/):
  python3 genuine/eikdlg/build_eikdlg.py
  python3 genuine/eikdlg/build_eikdlg.py --module=eikdlg --module=eikcdlg
  python3 genuine/eikdlg/build_eikdlg.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/eikdlg
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine" / "aplist"))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb                        # noqa: E402
import pack_multi                                 # noqa: E402
import build_aplist as base                       # noqa: E402 (proven helpers)
from elf2e32 import K_MAX_IMPORT_DLLS             # noqa: E402
from mke32 import (KImageCrcInitialiser, KDynamicLibraryUidValue,  # noqa: E402
                   uid_checksum, crc32_symbian, KImageDll)

UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
UPUI = UP / "uifw"
EIKSTD = UPUI / "EikStd"
EIKCTL = UPUI / "eikctl"
AVKON = UPUI / "AvKon"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
OSSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
APPSUP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"

UIKON = UP / "commonuisupport" / "uikon"
CONE = UP / "lafagnosticuifoundation" / "cone"
UILAF = UP / "commonuisupport" / "uilaf"
GUL = UP / "lafagnosticuifoundation" / "uigraphicsutils"
WSERV = base.WSERV
GDI = base.GDI
BITGDI = base.BITGDI
FBS = base.FBS
SCREENDRIVER = base.SCREENDRIVER
AARCH = base.AARCH
APPUTILS = base.APPUTILS
APMIME = base.APMIME
ECOM_INC = base.ECOM

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

CODE_BASE = gb.CODE_BASE
IAT_ALIGN = 16

MODULES = {
    "eikdlg": {
        "uid2": 0x1000008D,
        "uid3": 0x10004898,
        "mmp": EIKSTD / "dlgsrc" / "EIKDLG.MMP",
        "def": EIKSTD / "EABI" / "EIKDLGU.DEF",
        "srcdir": EIKSTD / "dlgsrc",
    },
    "eikcdlg": {
        "uid2": 0x1000008D,
        "uid3": 0x10004890,
        "mmp": EIKSTD / "cdlgsrc" / "EIKCDLG.MMP",
        "def": EIKSTD / "EABI" / "EIKCDLGU.DEF",
        "srcdir": EIKSTD / "cdlgsrc",
    },
}

# No macros are defined for either MMP: RD_UI_TRANSITION_EFFECTS_LIST is off,
# so aknlistloadertfx.lib is excluded by the parser itself; __SERIES60_30__ is
# off, so AknMediatorFacade.cpp is in.
INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[>"]')

# Extra reasons a genuine export slot has no body in a -fno-rtti, substitute-
# base-class build.  Kept identical to the accept-list the uikon test uses.
TRAP_PREFIXES = base.NO_SOURCE_TRAP_PREFIXES + ("_ZTh", "_ZTv")

# --- casefold include tree --------------------------------------------------
UIKON_IMPORTS_INC = PORT / "genuine" / "uikon" / "imports" / "inc"
AVKON_IMPORTS_INC = PORT / "genuine" / "avkon" / "imports" / "inc"
GFX_IMPORTS_INC = PORT / "genuine" / "gdi" / "imports" / "inc"

# epoc32/include layout rebuilt as a symlink tree from the genuine upstream
# headers; the EikStd component inc/src dirs are included alongside the
# UIKON/AVKON/EIKCTL dirs the dialog sources were written against.
CASEFOLD_DIRS = {
    "": [
        # The port-glue substitute headers (uikon/avkon imports + this
        # chunk's) come FIRST so they win the symlink race against the
        # genuine upstream headers they supersede -- the same order the
        # uikon chunk builds its tree with.
        IMPORTS / "inc", UIKON_IMPORTS_INC, AVKON_IMPORTS_INC,
        EIKSTD / "dlginc", EIKSTD / "dlgsrc", EIKSTD / "cdlginc",
        EIKSTD / "cdlgsrc", EIKSTD / "EABI", EIKSTD / "srvuiinc",
        EIKSTD / "coctlinc", EIKCTL / "inc", EIKCTL / "src", EIKCTL / "EABI",
        UPUI / "inc",
        AVKON / "inc", AVKON / "animdllinc", AVKON / "akncompamode" / "inc",
        AVKON / "notifinc", AVKON / "srcdata", AVKON / "CenRep",
        UIKON / "coreinc", UIKON / "srvinc", UIKON / "coresrc", UIKON / "srvsrc",
        CONE / "inc", CONE / "src",
        UILAF / "inc", UILAF / "resource", UPUI / "uiklaf" / "inc",
        GUL / "gulinc", GUL / "tulinc",
        UP / "lafagnosticuifoundation" / "bmpanimation" / "inc",
        UP / "lafagnosticuifoundation" / "graphicseffects",
        WSERV / "inc", WSERV / "inc" / "Graphics",
        GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
        GRAPH / "graphicsresourceservices" / "graphicsresourceinterface" / "inc",
        EKA / "include",
        KH / "halservices" / "hal" / "inc",
        KH / "userlibandfileserver" / "fileserver" / "inc",
        UIRES / "skins" / "AknSkins" / "inc",
        UIRES / "uigraphics" / "AknIcon" / "inc",
        UIRES / "layouts" / "aknlayout2" / "generated_inc",
        UIRES / "layouts" / "cdl" / "inc",
        UIRES / "layouts" / "cdl" / "CdlEngine" / "inc",
        UIRES / "pictographs" / "AknPictograph" / "inc",
        UIRES / "fontsupport" / "fontutils" / "FontUtils" / "inc",
        PDATA / "persistentstorage" / "centralrepository" / "include",
        PDATA / "featuremgmt" / "featuremgr" / "inc",
        PDATA / "persistentstorage" / "centralrepository" /
            "cenrepnotifierhandler" / "inc",
        TXTLOC / "textrendering" / "texthandling" / "inc",
        TXTLOC / "textrendering" / "textformatting" / "inc",
        TXTLOC / "textrendering" / "textformatting" / "form_and_etext_editor",
        TXTLOC / "textrendering" / "textformatting" / "tdata",
        TXTLOC / "textrendering" / "numberformatting" / "inc",
        TXTLOC / "textandlocutils" / "numbergrouping" / "inc",
        OSSRV / "genericservices" / "s60compatibilityheaders" /
            "commonengine" / "inc",
        APPSUP / "appfw" / "viewserver" / "inc",
        APPSUP / "appfw" / "apparchitecture" / "inc",
        APPUTILS, APMIME, ECOM_INC,
        IMPORTS / "inc",
    ],
    "graphics": [
        GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
        WSERV / "inc", WSERV / "inc" / "Graphics",
        GRAPH / "graphicsresourceservices" / "graphicsresourceinterface" / "inc",
        IMPORTS / "inc",
    ],
    "graphics/gdi": [GDI / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "uikon": [UIKON / "coreinc", UIKON / "coresrc", UIKON / "srvinc",
              UIKON / "srvsrc"],
    "uiklaf/private": [UILAF / "inc"],
    "uiklaf/public": [UILAF / "inc"],
    "uiklafgt": [UILAF / "resource"],
    "graphics/cone": [CONE / "inc"],
    "graphics/uigraphicsutils": [GUL / "gulinc"],
    "ecom": [ECOM_INC, IMPORTS / "inc"],
    "mda/client": [IMPORTS / "inc"],
    "graphics/sgresource": [GRAPH / "graphicsresourceservices" /
                            "graphicsresourceinterface" / "inc"],
    "centralrepository": [PDATA / "persistentstorage" / "centralrepository" /
                          "include", IMPORTS / "inc"],
    "aknlayout2": [UIRES / "layouts" / "aknlayout2" / "generated_inc",
                   IMPORTS / "inc"],
    "aknskins": [UIRES / "skins" / "AknSkins" / "inc", IMPORTS / "inc"],
    "aknicon": [UIRES / "uigraphics" / "AknIcon" / "inc", IMPORTS / "inc"],
    "cdl": [UIRES / "layouts" / "cdl" / "CdlEngine" / "inc", IMPORTS / "inc"],
    # slashed include: <SecondaryDisplay/AknSecondaryDisplayDefs.h>
    "SecondaryDisplay": [UP / "classicui_plat" /
                         "avkon_secondary_display_api" / "inc" /
                         "SecondaryDisplay"],
}

# OVERRIDE_NAMES headers are skipped by the tree entirely and resolve via the
# -I fallback instead.  barsc/barsread/bautils/estor: the uikon chunk's
# substitutes are supersets (never shadow them).  babitflags.h: the genuine
# ossrv Babitflags.h defines TBitFlags16/TBitFlags32 which the dialog sources
# and the uikon one-class stub lack.
OVERRIDE_NAMES = {"barsc.h", "barsread.h", "bautils.h", "estor.h",
                  "babitflags.h", "frmtlay.h", "openfont.h", "txtfrmat.h",
                  "txtfmlyr.h", "txtetext.h", "txtrich.h", "txtstyle.h",
                  "txtstyle.inl", "txtstyle_internal.h",
                  "txtstyle_internal.inl", "s32strm.h", "s32strm.inl", "s32std.h", "s32std.inl", "s32file.h", "s32file.inl", "s32filebufsize.h", "S32FileIter.h", "S32FileIter.inl", "s32stor.h", "s32stor.inl", "s32share.h", "s32share.inl", "s32buf.h", "s32buf.inl", "s32page.h", "s32page.inl",
                  # my imports/inc mediator substitute wins over the avkon one;
                  # the genuine APPARC headers (the uikon stubs predate the
                  # TExitMode nested enum that eikrted.h needs)
                  "MediatorCommandInitiator.h", "MediatorEventConsumer.h",
                  "MediatorEventProvider.h", "MediatorDomainUIDs.h", "s32mem.h", "s32mem.inl",
                  "apparc.h", "apaidpartner.h", "apaserverapp.h"}


def _plat_dirs(*packages):
    out = []
    for pkg in packages:
        short = pkg.name.rsplit(".", 1)[-1]
        for side in ("_plat", "_pub"):
            for leaf in ("inc", "loc"):
                out += sorted(p for p in pkg.glob(f"{short}{side}/*/{leaf}")
                              if p.is_dir())
    return out


CASEFOLD_DIRS[""] += _plat_dirs(
    UP, UIRES, TXTLOC, OSSRV,
    REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiaccelerator",
    APPSUP, GRAPH, REPO / "upstream-symbian" / "oss.FCL.sf.mw.platformthemes",
    REPO / "upstream-symbian" / "oss.FCL.sf.mw.mmuifw",
)


# --- MMP SOURCE-list parsing ------------------------------------------------
def parse_mmp_sources(mmp_path, macros=frozenset()):
    text = re.sub(r"//.*", "", mmp_path.read_text(errors="replace"))
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    sources, cond_stack, seen = [], [], set()

    def take():
        return all(c for c, _ in cond_stack)

    for raw in text.splitlines():
        s = raw.strip()
        m = re.match(r"#\s*if(n)?def\s+(\w+)", s)
        if m:
            cond_stack.append(((m.group(2) in macros) != bool(m.group(1)), None))
            continue
        m = re.match(r"#\s*if\s+(.*)", s)
        if m:
            cond, val = m.group(1), False
            neg = re.search(r"!\s*defined\s*\(\s*(\w+)\s*\)", cond)
            pos = re.search(r"(?<!!)defined\s*\(\s*(\w+)\s*\)", cond)
            if neg:
                val = neg.group(1) not in macros
            elif pos:
                val = pos.group(1) in macros
            cond_stack.append((val, None))
            continue
        if re.match(r"#\s*elif", s):
            cond_stack[-1] = (False, None)
            continue
        if re.match(r"#\s*else", s):
            taken, _ = cond_stack[-1]
            cond_stack[-1] = ((not taken) and all(c for c, _ in cond_stack[:-1]),
                              None)
            continue
        if re.match(r"#\s*endif", s):
            cond_stack.pop()
            continue
        if take():
            m = re.match(r"SOURCE\s+(.+)$", s)
            if m:
                for tok in m.group(1).split():
                    name = tok.strip()
                    if name and name.lower() not in seen:
                        seen.add(name.lower())
                        sources.append(name)
    return sources


# --- providers (resident genuine DLLs in genuine/build/) --------------------
PROVIDER_DEFS = [
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("bafl", base.UPOS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("apparc", AARCH / "eabi" / "APPARCU.DEF"),
    ("apfile", AARCH / "eabi" / "apfile_legacyu.def"),
    ("apgrfx", AARCH / "eabi" / "apgrfx_legacyu.def"),
    ("apserv", AARCH / "eabi" / "apserv_legacyu.def"),
    ("alist", AARCH / "eabi" / "alist_legacyu.def"),
    ("cone", CONE / "eabi" / "CONEU.DEF"),
    ("eikcore", UIKON / "eabi" / "EIKCOREU.DEF"),
    ("eiksrv", UIKON / "eabi" / "EIKSRVU.DEF"),
    ("eiksrvc", UIKON / "eabi" / "EIKSRVCU.DEF"),
    ("eikctl", EIKCTL / "EABI" / "EIKCTLU.DEF"),
    ("eikcoctl", EIKSTD / "EABI" / "EIKCOCTLU.DEF"),
    ("avkon", AVKON / "EABI" / "AVKONU.def"),
    ("aknnotify", AVKON / "EABI" / "AknNotifyU.DEF"),
    ("akncapserverclient",
     UPUI / "AknGlobalUI" / "AknCapServer" / "eabi" / "AknCapServerClientU.def"),
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" /
     "EComu.def"),
    ("estor", PDATA / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("centralrepository", PDATA / "persistentstorage" / "centralrepository" /
     "eabi" / "CENTRALREPOSITORYU.DEF"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
    # The genuine text layout engine (FORM.DLL, resident, built from
    # textformatting/eabi/FORMU.DEF by genuine/etext/build_etext.py; same fix
    # shape as genuine/eikctl/build_eikctl.py:PROVIDER_DEFS).  CTextLayout /
    # CTextView live in FORM, not ETEXT: while FORM was unbound here the
    # EIKDLG/EIKCDLG dialogs kept zero-returning stubs for the family
    # (obj/eikdlg_stubs.json kept 6).  FORM imports no eikdlg symbol, so no
    # cycle; appended last so no already-bound ordinal changes.
    ("form", TXTLOC / "textrendering" / "textformatting" / "eabi" /
     "FORMU.DEF"),
    # PHASE-28: the genuine dialog engine.  EIKCDLG.MMP line 70 itself names
    # eikdlg.lib (CEikDialog lives in EIKDLG.DLL, dlgsrc/EIKDIALG.CPP), but
    # this provider was never listed, so every CEikDialog symbol in EIKCDLG
    # fell to a zero-returning stub (61 of 63 entries in
    # obj/eikcdlg_stubs.json).  Measured consequence (ph28a 80070-80208):
    # CCoeScheduler::DisplayError -> AlertWin -> CEikAlertNotifier ->
    # CEikAlert::ConstructL -> CEikDialog::ConstructSleepingDialogL [STUB,
    # no BaseConstructL/CreateWindowL] -> Window().SetOrdinalPosition(0,
    # ECoeWinPriorityAlwaysAtFront-1) on a never-constructed RWindow ->
    # MWsClientClass::Write on a NULL iBuffer -> #PF -> KERN-EXEC -2 process
    # death.  EIKDLG.DLL is resident (genuine/build/EIKDLG.DLL, 296 exports,
    # loaded before EIKSRVS every boot) and imports no eikcdlg symbol, so no
    # cycle; appended last so no already-bound ordinal changes.
    ("eikdlg", EIKSTD / "EABI" / "EIKDLGU.DEF"),
]


def provider_images_resident():
    return {key for key, _ in PROVIDER_DEFS
            if (OUT / f"{key.upper()}.DLL").exists()}


# --- prefix header ----------------------------------------------------------
PREFIX = IMPORTS / "eikdlg_prefix.h"
PREFIX_HEADER = """// eikdlg_prefix.h -- PORT GLUE, not upstream source.
// Force-included (-include) into every EIKDLG/EIKCDLG translation unit, the
// same role genuine/uikon/imports/uikon_prefix.h and avkon_prefix.h play for
// their layers: the genuine sources assume a finished epoc32/include.
#ifndef __AK_EIKDLG_PREFIX_H__
#define __AK_EIKDLG_PREFIX_H__

// FEPBASE types the genuine editors_api headers (eikseced.h via
// aknQueryControl.h/Aknnumseced.h) require that the shared uikon fepbase.h
// substitute does not declare.  Declared FIRST: the prefix's own includes pull
// eikseced.h in.  Declaration-only port glue; nothing in the EIKDLG/EIKCDLG
// export tables mangles these names.  Kept inside this chunk's imports/ only.
class MFepInlineTextFormatRetriever;
class MFepPointerEventHandlerDuringInlineEdit;
class MCoeFepAwareTextEditor
	{
public:
	// CState lives on the Extension1 interface; keep the injected-class-name
	// unambiguous for the unqualified CState uses in eikseced.h.
	};
class MCoeFepAwareTextEditor_Extension1
	{
public:
	class CState;
	};
typedef MCoeFepAwareTextEditor_Extension1::CState CState;

// Types the genuine APPARC umbrella (apadoc.h) declares methods against but
// whose defining headers are absent from this tree (apgctl's CApaCommandLine
// / TApaEmbeddabilityFilter).  Forward declarations keep apadoc.h parsing;
// the uikon apgcli.h stub then satisfies the callers.
class CApaCommandLine;
class TApaEmbeddabilityFilter;

#include <e32std.h>
#include <e32base.h>
#include <babitflags.h>
#include <badesca.h>
#include <baerrhan.h>
#include <barsread.h>
#include <txtfrmat.h>
#include <frmtlay.h>
#include <apadef.h>
#include <apparc.h>
#include <apgcli.h>
#include <aknform.h>
#include <aknquerydialog.h>
#include <aknlistloadertfx.h>
#include <akntransitionutils.h>
#include <aknphysics.h>
#include <messagewindow.h>

// CEikCaptionedControl derives from MCoeCaptionRetrieverForFep (defined in
// the absent FEPBASE).  Full definition only after the e32 includes above
// (the method takes TDes&); every source TU includes eikcapc.h after the
// prefix, so the base class is complete in time.
class MCoeCaptionRetrieverForFep
	{
public:
	virtual void GetCaptionForFep(TDes& aCaption) const = 0;
protected:
	virtual ~MCoeCaptionRetrieverForFep() {}
	};
#endif
"""


def stub_body(module, symbols):
    body = [f"/* Generated by genuine/eikdlg/build_eikdlg.py: zero-returning\n"
            f"   port stubs for {module}: symbols the genuine sources call but\n"
            f"   whose library has no genuine image resident in genuine/build/.\n"
            f"   Manifest: obj/{module}_stubs.json. */\n.section .text\n"]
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


# --- casefold tree / helpers -------------------------------------------------
def build_include_tree(extra_scan_files=()):
    # Rebuilt from scratch every run so symlinks removed from CASEFOLD_DIRS
    # cannot linger and shadow this chunk's own substitute headers (the same
    # clean rebuild the aknnotify chunk uses for its stale inc/ tree).  A
    # stale avkon MediatorEventConsumer.h here used to redefine the class
    # declared by our combined MediatorCommandInitiator.h substitute.
    if INC_GEN.exists():
        for p in sorted(INC_GEN.rglob("*"), reverse=True):
            if p.is_file() or p.is_symlink():
                p.unlink()
            elif p.is_dir() and not any(p.iterdir()):
                p.rmdir()
    # babitflags.h: the dialog sources need TBitFlags16/TBitFlags32 from the
    # genuine ossrv Babitflags.h; the uikon one-class stub would otherwise win
    # the include order.  Pinned through this chunk's imports/inc (first -I).
    # frmtlay.h: same reasoning -- the genuine etext FRMTLAY.H defines
    # TCursorSelection/CTextLayout that EIKEDWIN.H/EIKSECED.H require and the
    # uikon stub lacks; the dialog layers are genuine etext clients.
    pins = {
        "babitflags.h": APPUTILS / "Babitflags.h",
        "frmtlay.h": TXTLOC / "textrendering" / "textformatting" / "inc" /
            "FRMTLAY.H",
        "openfont.h": TXTLOC / "fontservices" / "fontstore" / "inc" /
            "OPENFONT.H",
        # CParaFormat/TAlignment (gulalign.h, genuine frmtlay chain) -- the
        # uikon txtfrmat stub only covers TCharFormat.  Pin the whole genuine
        # etext family the FRMTLAY/TXTFRMAT chain pulls in, so the stub and
        # genuine CFormatLayer/CParaFormatLayer definitions never mix.
        "txtfrmat.h": TXTLOC / "textrendering" / "texthandling" / "inc" /
            "TXTFRMAT.H",
        "txtfmlyr.h": TXTLOC / "textrendering" / "texthandling" / "inc" /
            "TXTFMLYR.H",
        "txtetext.h": TXTLOC / "textrendering" / "texthandling" / "inc" /
            "TXTETEXT.H",
        "txtrich.h": TXTLOC / "textrendering" / "texthandling" / "inc" /
            "TXTRICH.H",
        "txtstyle.h": TXTLOC / "textrendering" / "texthandling" / "inc" /
            "TXTSTYLE.H",
        "txtstyle.inl": TXTLOC / "textrendering" / "texthandling" / "inc" /
            "TXTSTYLE.INL",
        "txtstyle_internal.h": TXTLOC / "textrendering" / "texthandling" /
            "inc" / "TXTSTYLE_INTERNAL.H",
        "txtstyle_internal.inl": TXTLOC / "textrendering" / "texthandling" /
            "inc" / "TXTSTYLE_INTERNAL.INL",
        # s32strm.h: the genuine store header (with the MExternalizer/
        # MInternalizer templates fldset.h needs); ESTOR is resident, so the
        # genuine shape is available and preferable to the uikon stub.
        "s32strm.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32STRM.H",
        "s32strm.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32STRM.INL",
        "s32std.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32STD.H",
        "s32std.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32STD.INL",
        "s32file.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32FILE.H",
        "s32file.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32FILE.INL",
        "s32filebufsize.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32FILEBUFSIZE.H",
        "S32FileIter.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32FileIter.h",
        "S32FileIter.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32FileIter.inl",
        # ReadHBufCL (EIKDPSEL.CPP) -- the uikon barsread stub lacks it; the
        # genuine BAFL header is self-contained.
        "barsread.h": OSSRV / "lowlevellibsandfws" / "apputils" / "inc" /
            "BARSREAD.H",
        # The genuine s32file.h chain needs the real store-internal headers
        # (TStreamExchange/RFileBuf live in s32share.h); the uikon s32stor
        # stub predates the pin and lacks them.
        "s32stor.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32STOR.H",
        "s32stor.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32STOR.INL",
        "s32share.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32SHARE.H",
        "s32share.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32SHARE.INL",
        "s32buf.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32BUF.H",
        "s32buf.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32BUF.INL",
        "s32page.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32PAGE.H",
        "s32page.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32PAGE.INL",
        # genuine APPARC umbrella + its partner interface (the uikon stubs
        # predate the MApaEmbeddedDocObserver::TExitMode enum eikrted.h needs)
        "apparc.h": APPSUP / "appfw" / "apparchitecture" / "inc" /
            "APPARC.H",
        "apaidpartner.h": APPSUP / "appfw" / "apparchitecture" / "inc" /
            "apaidpartner.h",
        # RBufWriteStream (AknMediatorFacade.h member) -- genuine s32mem
        "s32mem.h": PDATA / "persistentstorage" / "store" / "INC" /
            "S32MEM.H",
        "s32mem.inl": PDATA / "persistentstorage" / "store" / "INC" /
            "S32MEM.INL",
        # genuine ApaServerApp.h: RApaAppServiceBase(RSessionBase)/
        # CApaAppServiceBase/TCustomResult, which the uikon apaserverapp.h
        # stub lacks and genuine EikServerApp.h/akncapserverclient.h need
        "apaserverapp.h": APPSUP / "appfw" / "apparchitecture" / "inc" /
            "ApaServerApp.h",
    }
    for name, src in pins.items():
        link = IMPORTS / "inc" / name
        if not link.exists() and not link.is_symlink() and src.exists():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(src.resolve())
    # <graphics/X.h>: the genuine OPENFONT.H's rom-merged include paths; the
    # referenced headers live flat in the fontstore inc dir.  Mirror the whole
    # family under imports/inc/graphics/.
    gdir = IMPORTS / "inc" / "graphics"
    gdir.mkdir(parents=True, exist_ok=True)
    for src in (TXTLOC / "fontservices" / "fontstore" / "inc").glob("*.h"):
        glink = gdir / src.name
        if not glink.exists() and not glink.is_symlink():
            glink.symlink_to(src.resolve())
    # ...and flat (OPENFONT.H also includes its siblings unqualified).
    for pat in ("*.h", "*.H"):
        for src in (TXTLOC / "fontservices" / "fontstore" / "inc").glob(pat):
            flink = IMPORTS / "inc" / src.name
            if not flink.exists() and not flink.is_symlink():
                flink.symlink_to(src.resolve())
    # Stale casefold symlinks from earlier runs must not shadow the pins
    # (INC_GEN comes first in the -I order).  The alias loop creates several
    # case spellings per file, so match on lowercase.
    override_lower = {n.lower() for n in OVERRIDE_NAMES}
    for stale in list(INC_GEN.iterdir()):
        if stale.is_symlink() and stale.name.lower() in override_lower:
            stale.unlink()
    for sub, dirs in CASEFOLD_DIRS.items():
        target_dir = INC_GEN / sub
        target_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if not srcdir.is_dir():
                continue
            for f in sorted(srcdir.iterdir(), key=lambda p: (p.name, str(p))):
                if f.is_file() and f.name.lower() not in OVERRIDE_NAMES:
                    files.append(f)
        # starved include dirs from the other chunks carry supersets of the
        # shared headers (barsc/barsread/bautils/estor) -- never shadow them.
        for d in (UIKON_IMPORTS_INC, AVKON_IMPORTS_INC):
            if d.is_dir():
                for f in sorted(d.iterdir(), key=lambda p: p.name):
                    if f.is_file() and f.name.lower() not in OVERRIDE_NAMES:
                        files.append(f)
        for f in files:
            for alias in (f.name, f.name.lower(), f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix,
                          f.stem.upper() + f.suffix.upper(),
                          f.stem[0].lower() + f.stem[1:] + f.suffix,
                          f.stem[0].upper() + f.stem[1:] + f.suffix):
                link = target_dir / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())
        byfold = {}
        for f in files:
            link = target_dir / f.name
            if link.is_symlink() or link.exists():
                byfold.setdefault(f.name.lower(), link)
        for f in list(files) + list(extra_scan_files):
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            for m in INCLUDE_RE.finditer(text):
                name = m.group(1)
                if "/" in name or (target_dir / name).exists():
                    continue
                link = byfold.get(name.lower())
                if link is not None:
                    alias = target_dir / name
                    if not alias.exists() and not alias.is_symlink():
                        alias.symlink_to(link.resolve())
    # AVKON's build generated the compile-time resource headers (.rsg) and
    # bitmap-id enums (.mbg) from the genuine .rss/.bmp sources; reuse those
    # generated bytes read-only, mirrored into this chunk's tree.  The avkon
    # chunk's casefold tree (genuine/avkon/inc) and obj/ carry the full set.
    AVKON_GEN = PORT / "genuine" / "avkon"
    for src_dir in (AVKON / "inc", AVKON_GEN / "inc", AVKON_GEN / "obj", OBJ):
        if not src_dir.is_dir():
            continue
        for f in src_dir.iterdir():
            # eikcdlg.rsg is generated by generate_eikcdlg_rsg() from THIS
            # chunk's genuine Eikcdlg.rss into obj/.  avkon/obj carries a
            # stale 0-byte copy that must never shadow it.
            if (f.is_file() and f.suffix.lower() in (".rsg", ".mbg")
                    and f.name.lower() != "eikcdlg.rsg"):
                for alias in (f.name, f.name.lower()):
                    link = INC_GEN / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())
    gfx = INC_GEN / "gfxtranseffect" / "gfxtranseffect.h"
    gfx.parent.mkdir(parents=True, exist_ok=True)
    if not gfx.exists() and not gfx.is_symlink():
        src = UP / "lafagnosticuifoundation" / "graphicseffects" / "inc" / \
            "GfxTransEffect.h"
        if src.exists():
            gfx.symlink_to(src.resolve())


def includes_for():
    incs = [INC_GEN, IMPORTS / "inc", UIKON_IMPORTS_INC, AVKON_IMPORTS_INC,
            AVKON / "inc"]
    if GFX_IMPORTS_INC.is_dir():
        incs.append(GFX_IMPORTS_INC)
    return incs + list(gb.GENUINE_INCLUDES)


# --- resource header (EIKCDLG's START RESOURCE block) ------------------------
RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"


def generate_eikcdlg_rsg():
    """Run the genuine host rcomp over Eikcdlg.rss (EIKCDLG.MMP's START
    RESOURCE block) and link the generated eikcdlg.rsg into the casefold
    tree.  Generated bytes land ONLY in this chunk's obj/."""
    rsg = OBJ / "eikcdlg.rsg"
    primary = INC_GEN / "eikcdlg.rsg"
    # A stale avkon/obj/eikcdlg.rsg symlink may already occupy the name;
    # only reuse the alias when it points at THIS chunk's generated header.
    if (primary.is_symlink() and primary.resolve() == rsg.resolve()
            and rsg.exists()):
        return
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    rss = EIKSTD / "cdlgsrc" / "Eikcdlg.rss"
    pp = OBJ / "eikcdlg_pp.rss"
    rsc = OBJ / "eikcdlg.rsc"
    incs = [f"-I{p}" for p in (INC_GEN, IMPORTS / "inc", UIKON_IMPORTS_INC,
                               AVKON_IMPORTS_INC,
                               UP / "classicui_plat" /
                               "avkon_localised_texts_api" / "loc")
            if Path(p).is_dir()]
    # rcomp has no preprocessor of its own: the reference build runs cpp over
    # the .rss first.  -P drops the #line markers, -C keeps comments.
    r = run("gcc", "-E", "-x", "c", "-P", *incs, str(rss), "-o", str(pp))
    if r.returncode:
        raise SystemExit(f"[eikcdlg] cpp pre-pass failed for {rss}")
    r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
    if r.returncode:
        raise SystemExit(f"[eikcdlg] rcomp failed for {rss}")
    for alias in ("eikcdlg.rsg", "EIKCDLG.rsg", "EIKCDLG.RSG"):
        link = INC_GEN / alias
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(rsg.resolve())
    print(f"[eikcdlg] rcomp Eikcdlg.rss -> eikcdlg.rsg "
          f"({rsg.stat().st_size} bytes)")


def run(*args, **kw):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout + r.stderr)
    return r


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def compile_all(sources, incs, defines, module):
    # -Wno-narrowing: the same concession the avkon build makes for genuine
    # headers that initialise TInt32 from a >0x7fffffff literal (vwsdef.h).
    # -fpermissive: genuine EIKEDWIN.H line 1564 has an extra member
    # qualification (TInt CEikEdwin::AknEditorFlags();) that gcc rejects
    # outright; the reference compilers accepted it.
    flags = list(gb.COMPILE_FLAGS) + ["-Wno-narrowing", "-fpermissive"]
    objs, failures = [], []
    for i, src in enumerate(sources):
        obj = OBJ / f"{module}_{src.stem}_{i}.o"
        cmd = ["g++"] + flags
        cmd += ["-include", str(PREFIX)]
        cmd += [f"-I{i}" for i in incs]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
        print(f"[{module}] compile {src.name}", flush=True)
        r = run(*cmd, echo=False)
        if r.returncode:
            failures.append((src, r.stdout + r.stderr))
            if obj.exists():
                obj.unlink()
        else:
            objs.append(obj)
    return objs, failures


# --- module build ------------------------------------------------------------
def build_module(module, compile_only=False):
    info = MODULES[module]
    sources = parse_mmp_sources(info["mmp"])
    if not sources:
        raise SystemExit(f"[{module}] MMP yielded no SOURCE list")
    srcdir = info["srcdir"]
    byname = {f.name.lower(): f for f in srcdir.iterdir() if f.is_file()}
    srcs = []
    for s in sources:
        p = byname.get(s.lower())
        if p is None:
            raise SystemExit(f"[{module}] missing source: {srcdir}/{s}")
        srcs.append(p)
    srcs += sorted(IMPORTS.glob("*.cpp"))

    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES)
    PREFIX.write_text(PREFIX_HEADER)

    objs, failures = compile_all(srcs, incs, defines, module)
    if failures:
        for src, out in failures:
            sys.stderr.write(f"\n=== FAIL {src} ===\n{out[-3500:]}\n")
        raise SystemExit(f"[{module}] {len(failures)} source(s) failed to "
                         f"compile")
    print(f"[{module}] compiled {len(srcs)} translation units")

    undef = base.undefined_in(objs) - base.defined_symbols(objs)
    euser = {name: ordinal for ordinal, name in
             gb.parse_def(EKA / "bx86gcc" / "euseru.def")}
    providers, resident = [], provider_images_resident()
    for key, deff in PROVIDER_DEFS:
        if key in resident:
            providers.append((key, {n: o for o, n in gb.parse_def(deff)}))
    order = {key: i for i, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":
            continue
        if sym in euser:
            imports.append((sym, "euser", euser[sym]))
            continue
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
    # variant/qemu_variant.h KE32MaxImportDlls caps an image at 9 distinct
    # provider blocks.  EIKCOCTL became resident after this chunk was
    # authored, which would push EIKDLG to 10 blocks; keep euser plus the 8
    # providers with the most bound symbols and demote the remainder to this
    # chunk's zero-returning port stubs (the aknnotify recipe).  The image's
    # export ordinals are unaffected by which provider binds a symbol.
    from collections import Counter
    counts = Counter(p for _, p, _ in imports)
    if len(counts) > K_MAX_IMPORT_DLLS:
        keep = {"euser"} | {p for p, _ in
                            counts.most_common(K_MAX_IMPORT_DLLS)}
        demoted = [imp for imp in imports if imp[1] not in keep]
        imports = [imp for imp in imports if imp[1] in keep]
        stubs.extend(sym for sym, _, _ in demoted)
        for p, n in sorted(Counter(imp[1] for imp in demoted).items()):
            print(f"[{module}] import-block limit {K_MAX_IMPORT_DLLS}: "
                  f"demoting provider {p} ({n} imports) to stubs")
    print(f"[{module}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    if compile_only:
        for s in stubs[:40]:
            print(f"    stub {s}")
        if len(stubs) > 40:
            print(f"    ... and {len(stubs) - 40} more")
        return None

    exports = base.def_entries(info["def"])
    defined = base.defined_symbols(objs)
    missing = [(o, n, ab) for o, n, ab in exports if n not in defined]
    traps = [(o, n, ab) for o, n, ab in missing
             if ab or n.startswith(TRAP_PREFIXES) or "9__va_list" in n]
    fatal = [(o, n, ab) for o, n, ab in missing
             if not ab and not n.startswith(TRAP_PREFIXES)
             and "9__va_list" not in n]
    if fatal:
        raise SystemExit(f"[{module}] {len(fatal)} def exports have no "
                         f"implementing symbol and no trap policy, e.g. "
                         f"{[(o, n) for o, n, _ in fatal[:12]]}")
    if traps:
        body = ["/* Generated by genuine/eikdlg/build_eikdlg.py: unimplemented\n"
                "   genuine export slots (ABSENT/RTTI/thunk/varargs objects). */\n"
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
        traps_obj = write_asm(IMPORTS / f"{module}_traps.S", "".join(body))
    else:
        traps_obj = None
    (OBJ / f"{module}_traps.json").write_text(json.dumps(
        {"module": module, "def": str(info["def"]),
         "trapped": [{"ordinal": o, "name": n, "absent": ab}
                     for o, n, ab in traps]}, indent=1) + "\n")
    print(f"[{module}] {len(traps)} export slot(s) trapped "
          f"({len(exports) - len(traps)} implement a genuine body)")

    stub_obj = write_asm(IMPORTS / f"{module}_stubs.S",
                         stub_body(module, stubs))
    (OBJ / f"{module}_stubs.json").write_text(json.dumps(
        {"module": module, "stubs": stubs}, indent=1) + "\n")

    pad = OBJ / f"{module}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{module}_export_pad.o"
    if run("gcc", "-m32", "-c", pad, "-o", pad_obj).returncode:
        raise SystemExit(f"[{module}] export pad asm failed")

    entry_obj = write_asm(OBJ / f"{module}_entry.S", base.ENTRY_STUB)
    thunk_body = ["/* Generated by genuine/eikdlg/build_eikdlg.py: PE2 import "
                  "thunks. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{module}_thunks.S", "".join(thunk_body))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[{module}] {len(blocks)} provider blocks exceed "
                         f"KE32MaxImportDlls={K_MAX_IMPORT_DLLS}")
    for key, ords in blocks:
        print(f"[{module}] import block {key}: {len(ords)} slot(s)")

    script = HERE / "link_dll_eikdlg.ld"
    all_objs = [entry_obj] + objs + [thunk_obj, stub_obj, pad_obj]
    if traps_obj:
        all_objs.append(traps_obj)

    pass1 = OBJ / f"{module}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{module}] pass1 link failed")
    iat_start = (base.text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{module}] text end {base.text_end(pass1):#x} -> IAT at "
          f"{iat_start:#x} ({len(imports)} slots / {len(blocks)} provider(s))")

    elf = OBJ / f"{module}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{module}] final link failed")

    symbols = base.elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp, _ in exports:
        if exp not in symbols:
            raise SystemExit(f"[{module}] export {ordinal} {exp!r} has no "
                             f"ELF symbol (not implemented, not trapped)")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{module}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{module}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=info["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, info["uid2"],
                     info["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, info["uid2"],
                                  info["uid3"]))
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
    struct.pack_into("<I", blob, 20,
                     crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{module.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{module}] exports={len(targets)} dir at code+{export_dir_off:#x} "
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

    modules = args.module or ["eikcdlg", "eikdlg"]
    INC_GEN.mkdir(parents=True, exist_ok=True)
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    srcfiles = []
    for m in modules:
        info = MODULES[m]
        for s in parse_mmp_sources(info["mmp"]):
            p = info["srcdir"] / s
            if p.exists():
                srcfiles.append(p)
    build_include_tree(srcfiles)
    if "eikcdlg" in modules:
        generate_eikcdlg_rsg()
    for m in modules:
        out = build_module(m, args.compile_only)
        if out:
            r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
            if r.returncode:
                raise SystemExit(f"[{m}] e32read rejected {out}")
            print(f"[{m}] e32read: OK")
            print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
