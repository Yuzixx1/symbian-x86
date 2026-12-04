#!/usr/bin/env python3
"""build_avkon.py -- build the GENUINE AVKON.DLL (the S60 UI framework) as PE2 E32.

Sources are the unmodified files named by the real MMP in
upstream-symbian/oss.FCL.sf.mw.classicui/uifw/AvKon (read-only, never written):

  group/avkon.mmp   target avkon.dll  UID 0x1000008D 0x100056C6
                    SOURCE list parsed from the MMP itself (the same
                    #ifdef/#else evaluation the reference abld build does,
                    with the MMP's MACRO TFX_USE_WCHANGE_EVENT defined and
                    __SERIES60_SETTINGS_PROTECTION / RD_SPLIT_VIEW undefined)
                    -> 195 sources from ../src.
  Exports: EABI/AVKONU.def (~4600 entries, Itanium-mangled GCC names --
                    already the mangling this toolchain emits, so the map is
                    the identity), taken POSITIONALLY.

This is the next layer after CONE/EIKCORE/EIKSRV (genuine/uikon/): AVKON.DLL
is the Series 60 UI framework that sits on UIKON and provides CAknAppUi,
CAknView, lists, setting pages, popups and the rest of the S60 look.

Conventions (compile flags, define set, casefold include tree, two-pass
exports+imports link, PE2 packing, e32read validation) are the proven
genuine-source pipeline: tools/genuine_build.py plus the helpers of
genuine/aplist/build_aplist.py (the same reuse genuine/appfw/build_appfw.py
makes); PE2 packing with N provider blocks is genuine/pack_multi.py.

Provider images are the genuine DLLs already resident in genuine/build/
(euser, cone, eikcore, eiksrv, eiksrvc, bafl, apparc, apfile, apgrfx, apserv,
alist, ecom, efsrv, gdi, fbscli, bitgdi, ws32, estor, aknskins,
aknlayout2scalable).  Every library the MMP links that no resident image
provides yet (eikcoctl, eikctl, eikdlg, egul, etext, form, fepbase, AknIcon,
AknLayout2, cenrep, featmgr, ...) gets a stub ONLY here, under
genuine/avkon/imports/ -- declared by the
substitute headers in imports/inc and (when the generated fallback fires)
zero-returning asm symbols recorded in obj/avkon_stubs.json.

Usage (from qemu-port/):
  python3 genuine/avkon/build_avkon.py                  # build AVKON.DLL
  python3 genuine/avkon/build_avkon.py --compile-only   # report imports/stubs
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/avkon
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine" / "aplist"))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb                        # noqa: E402
import pack_multi                                 # noqa: E402
import build_aplist as base                       # noqa: E402 (helpers)
from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS   # noqa: E402
from mke32 import (KImageCrcInitialiser, KDynamicLibraryUidValue,  # noqa: E402
                   uid_checksum, crc32_symbian, KImageDll)

AVKON = (REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui" /
         "uifw" / "AvKon")
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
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
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
OSSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
APPSUP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

CODE_BASE = gb.CODE_BASE
IAT_ALIGN = 16
UPSTORE = base.REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" / \
    "persistentstorage" / "store"

MODULE_MMP = AVKON / "group" / "avkon.mmp"
MODULE_DEF = AVKON / "EABI" / "AVKONU.def"
MODULE_UID2 = 0x1000008D
MODULE_UID3 = 0x100056C6

# The MMP's three START RESOURCE blocks; rcomp generates each one's .rsg
# (the compile-time resource-id header every AvKon source includes).
RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"
RESOURCES = ["avkon", "AknPriv", "smiley"]
# avkon.rss includes <eikctl.rsg> (the EIKCTL resource-id header); the EIKCTL
# image is not built in this tree yet, so generate its .rsg the same way, from
# its genuine upstream .rss, into this chunk's obj/ only.
EIKCTL_RSS = UP / "uifw" / "eikctl" / "src" / "EIKCTL.RSS"

# Port-owned source overrides: same-named files under HERE/"src" replace
# their upstream counterparts (the upstream tree is read-only).  Currently
# only aknApp.cpp: its genuine CAknApplication::PreDocConstructL raises
# transition-effect events through the iAvkonEnv macro
# ((CAknEnv*)iEikonEnv->Extension()), which reads app-object members at
# offsets the port's (smaller) CAknApplication/CEikApplication layout does
# not have -- app objects built from the port headers fault there
# (BCTESTPANE at this+0x10 == 0x30000000).  The port copy skips only those
# TransitionEvent call sites; everything else is byte-identical to upstream.
SRC_OVERRIDES = {
    "aknapp.cpp": HERE / "src" / "aknApp.cpp",
}


def resolve_source(name_lower, upstream_path):
    """Return the port-owned override for a source when one exists."""
    override = SRC_OVERRIDES.get(name_lower)
    if override is not None and override.exists():
        return override
    return upstream_path

# --- casefold include tree (epoc32/include layout) --------------------------
CASEFOLD_DIRS = {
    "": [
        # AvKon's own headers
        AVKON / "inc", AVKON / "animdllinc", AVKON / "akncompamode" / "inc",
        AVKON / "notifinc", AVKON / "srcdata", AVKON / "CenRep",
        # classicui plate files named by the MMP's absolute /sf/... USERINCLUDEs
        UP / "classicui_plat" / "extended_notifiers_api" / "inc",
        UP / "classicui_plat" / "notifiers_api" / "inc",
        # the UIKON layer this chunk builds on
        UIKON / "coreinc", UIKON / "srvinc", UIKON / "coresrc", UIKON / "srvsrc",
        CONE / "inc", CONE / "src",
        UILAF / "inc", UILAF / "resource", UP / "uifw" / "uiklaf" / "inc",
        GUL / "gulinc", GUL / "tulinc",
        UP / "uifw" / "eikctl" / "inc",
        UP / "lafagnosticuifoundation" / "bmpanimation" / "inc",
        UP / "lafagnosticuifoundation" / "graphicseffects" / "inc",
        UP / "uifw" / "AvKon" / "AknListLoaderTfx" / "src",
        UP / "uifw" / "AvKon" / "AknTransitionUtils" / "inc",
        UP / "uifw" / "EikStd" / "coctlinc",
        UP / "uifw" / "EikStd" / "dlginc", UP / "uifw" / "EikStd" / "srvuiinc",
        UP / "uifw" / "inc",
        # graphics / kernel / fileserver
        WSERV / "inc", WSERV / "inc" / "Graphics",
        GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
        GRAPH / "graphicsresourceservices" / "graphicsresourceinterface" / "inc",
        EKA / "include",
        KH / "halservices" / "hal" / "inc",
        KH / "userlibandfileserver" / "fileserver" / "inc",
        # uiresources components the MMP links (skins, icons, layout, cdl,
        # pictograph, fonts)
        UIRES / "skins" / "AknSkins" / "inc",
        UIRES / "uigraphics" / "AknIcon" / "inc",
        UIRES / "layouts" / "aknlayout2" / "generated_inc",
UIRES / "layouts" / "cdl" / "inc",
        UIRES / "layouts" / "cdl" / "CdlEngine" / "inc",
        UIRES / "pictographs" / "AknPictograph" / "inc",
        UIRES / "fontsupport" / "fontutils" / "FontUtils" / "inc",
        # persistentdata: cenrep, featmgr, cenrepnotifierhandler
        PDATA / "persistentstorage" / "centralrepository" / "include",
        PDATA / "featuremgmt" / "featuremgr" / "inc",
        PDATA / "persistentstorage" / "centralrepository" /
            "cenrepnotifierhandler" / "inc",
        # textandloc: etext, form, fepbase, numberconversion, numbergrouping,
        # ptiengine, fontservices
        TXTLOC / "textrendering" / "texthandling" / "inc",
        TXTLOC / "textrendering" / "textformatting" / "inc",
        TXTLOC / "textrendering" / "textformatting" / "form_and_etext_editor",
        TXTLOC / "textrendering" / "textformatting" / "tdata",
        TXTLOC / "textrendering" / "numberformatting" / "inc",
        TXTLOC / "textandlocutils" / "numbergrouping" / "inc",
        # ossrv: commonengine compatibility headers, insock, phoneclient
        OSSRV / "genericservices" / "s60compatibilityheaders" / "commontsy",
        OSSRV / "genericservices" / "s60compatibilityheaders" / "commonengine" /
            "inc",
        OSSRV / "genericservices" / "s60compatibilityheaders" /
            "commonengineresources" / "inc",
        # appsupport: viewcli
        APPSUP / "appfw" / "viewserver" / "inc",
        APPSUP / "appfw" / "apparchitecture" / "inc",
        APPUTILS, APMIME, ECOM_INC,
        # the genuine stream store headers (s32strm.h etc., store INC) and the
        # fntstr chunk's font headers (openfont.h with TOpenFontSpec); both
        # are read-only from this chunk
        UPSTORE / "INC",
        PORT / "genuine" / "fonts" / "fntstr" / "inc",
        IMPORTS / "inc",
    ],
    # "SecondaryDisplay/AknSecondaryDisplayDefs.h" keeps its directory prefix
    "SecondaryDisplay": [UP / "classicui_plat" /
                         "avkon_secondary_display_api" / "inc" /
                         "SecondaryDisplay"],
    # <ctsy/serviceapi/ctsydomainpskeys.h>: the commontsy stub re-exports the
    # real keys file; the substitute supplies the keys (CTSY package absent).
    "ctsy/serviceapi": [IMPORTS / "inc" / "ctsy" / "serviceapi"],
    # the epoc32/include/graphics prefix: fontstore's openfontconstants.h and
    # the other exported graphics headers live here
    "graphics": [
        GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
        WSERV / "inc", WSERV / "inc" / "Graphics",
        GRAPH / "graphicsresourceservices" / "graphicsresourceinterface" / "inc",
        # the epoc32/include/graphics prefix also carries fontstore's
        # openfontconstants.h
        TXTLOC / "fontservices" / "fontstore" / "inc",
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
    "aknlayout2": [UIRES / "layouts" / "aknlayout2" / "generated_inc", IMPORTS / "inc"],
    "aknskins": [UIRES / "skins" / "AknSkins" / "inc", IMPORTS / "inc"],
    "aknicon": [UIRES / "uigraphics" / "AknIcon" / "inc", IMPORTS / "inc"],
    "cdl": [UIRES / "layouts" / "cdl" / "CdlEngine" / "inc", IMPORTS / "inc"],
}

# BAFL/ESTOR are now genuine resident images: prefer their genuine headers
# (barsc/barsread/bautils/estor/s32*) over the uikon chunk's substitutes.
OVERRIDE_NAMES = set()
UIKON_IMPORTS_INC = PORT / "genuine" / "uikon" / "imports" / "inc"

# The plate files (<pkg>_plat/<api>/inc, <pkg>_pub/<api>/inc) are where the
# reference build's epoc32/include gets most of the framework headers the
# AvKon sources include (AknsUtils.h, aknlayout2*.h, aknlayoutmetrics.h,
# touchfeedback, hwrmlight, ...).  Glob them rather than naming 200 dirs.
def _plat_dirs(*packages):
    out = []
    for pkg in packages:
        short = pkg.name.rsplit(".", 1)[-1]     # oss.FCL.sf.mw.classicui -> classicui
        for side in ("_plat", "_pub"):
            for leaf in ("inc", "loc"):
                out += sorted(p for p in pkg.glob(f"{short}{side}/*/{leaf}")
                              if p.is_dir())
    return out


CASEFOLD_DIRS[""] += _plat_dirs(
    UP, UIRES, TXTLOC, OSSRV, REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiaccelerator",
    APPSUP, GRAPH, REPO / "upstream-symbian" / "oss.FCL.sf.mw.platformthemes",
    REPO / "upstream-symbian" / "oss.FCL.sf.mw.mmuifw",
)

# --- MMP SOURCE-list parsing (the reference abld conditional model) ---------
# The MACRO lines and the absence of __SERIES60_SETTINGS_PROTECTION and
# RD_SPLIT_VIEW below reproduce the reference build's macro set; the parser
# evaluates the MMP's own #if/#else, so the source list stays genuine.

# The reference build's feature-macro set, read off the genuine def + MMP:
# the def has PreviewPopUp/animation/scalable exports (gates ON) and no
# CAknViewNavigator / Hindi / Marathi exports (gates OFF); the
# RD_UI_TRANSITION_EFFECTS_LIST branch must be taken because the #else branch
# of eikfrlbd.cpp's DrawFormatted redeclares a variable the #if branch's
# sibling already declared (a genuine source bug the reference build avoided
# by defining the macro).
MMP_DEFAULT_MACROS = {
    "TFX_USE_WCHANGE_EVENT",
    "RD_UI_TRANSITION_EFFECTS_LIST",
    "RD_UI_TRANSITION_EFFECTS_POPUPS",
    "RD_UI_TRANSITION_EFFECTS_PHASE2",
    "RD_SCALABLE_UI_V2",
    "RD_ANIMATION_EFFECTS",
    "RD_PREVIEW_POPUP",
    "RD_TOUCH2",
    "RD_BLANKING_TEXT",
    "RD_NO_DIALOG_BORDERS",
}

# Sources compiled with RTTI (genuine dynamic_cast sites).
RTTI_SOURCES = {"aknnavi.cpp", "aknnavide.cpp"}

# #include <x.h> / #include "x.h" -- the spellings actually referenced.
INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[>"]')


def parse_mmp_sources(mmp_path, macros):
    text = re.sub(r"//.*", "", mmp_path.read_text(errors="replace"))
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    sources, cond_stack = [], []
    seen = set()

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


# --- providers ---------------------------------------------------------------
# Resident genuine images in genuine/build/ that AVKON.DLL imports from, in
# block order (EUSER is handled separately by the euser ordinal path in the
# helpers).  A provider here means: the image exists AND the tree carries its
# genuine eabi .def, so the loader can bind the slot at load time.  The key is
# the lowercased stem of the image file in genuine/build/ (the loader derives
# "\<KEY>.DLL" from it; keys longer than KE32DllKeyLen go through the loader's
# long-key side table, which already names aknlayout2scalable).  Libraries the
# MMP links that are NOT in the list (egul, etext, form, fepbase, AknIcon,
# AknLayout2, cenrep, featmgr, ...) resolve to imports/-stubs, never to fake
# imports.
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
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" / "EComu.def"),
    ("estor", base.REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata" /
     "persistentstorage" / "store" / "eabi" / "estor3.def"),
    # The two S60 correctness wins still inside the block budget: the layout
    # engine every TAknWindowLineLayout construction goes through, and the
    # skin-instance library behind every AknsUtils::SkinInstance() call.
    # Both are genuine images built from their own EABI def (positional
    # exports), and neither imports avkon, so no cycle.  Appended last, so no
    # symbol already bound to an earlier provider changes its ordinal.
    ("aknlayout2scalable", UIRES / "layouts" / "aknlayout2" / "EABI" /
     "AknLayout2ScalableU.DEF"),
    ("aknskins", UIRES / "skins" / "AknSkins" / "EABI" / "AKNSKINSU.DEF"),
    # The genuine CDL engine is the only implementation of
    # CdlEngine::CreateCdlEngineL (CdlEngineU.def ordinal 64, NONAME).  Before
    # this provider was added AVKON kept that call as a local zero-return stub,
    # so CAknEnv::ConstructL -- reached from EIKCORE's genuine
    # LafEnv::HandleExtensionEventL -- never created the engine TLS and
    # CCdlEngine::Instance panicked ECdlEngPanic_NoEngine.  Bind the real
    # thread-mode engine instead.  CDLENGINE imports no AVKON symbol, so this
    # adds no cycle; appended last so no earlier ordinal changes.
    ("cdlengine", UIRES / "layouts" / "cdl" / "CdlEngine" / "EABI" /
     "CdlEngineU.DEF"),
    # The genuine Central Repository client (CENTRALREPOSITORYU.DEF, positional
    # NONAME ordinals; the image is genuine/build/CENTRALREPOSITORY.DLL, which
    # imports only EUSER, so no cycle).  Before this provider the CRepository
    # import slots (NewL @14, Get(TUint32,TInt&) @9, Get(TUint32,TDes16&) @7,
    # Set @11/@13, NewLC @16, FindEqL @27, Notify* @3/@5) were zero-return
    # local stubs, so CAknAppUiBase::BaseConstructL's
    # TRAPD(err, CRepository::NewL(KCRUidDefaultAppOrientation)) got err=0
    # with a NULL pointer and faulted on the delete; now they bind to the
    # genuine client, which either returns a real CRepository or leaves with
    # KErrNotFound the genuine TRAPD already handles.  Same proven provider
    # key CONE/EIKCORE/EIKSRV already import under.  Appended last: no symbol
    # already bound to an earlier provider changes its ordinal.  The
    # cenrepnotifierhandler symbols (CCenRepNotifyHandler*) stay stubs until
    # that library is built as a genuine image.
    ("centralrepository", PDATA / "persistentstorage" / "centralrepository" /
     "eabi" / "CENTRALREPOSITORYU.DEF"),
    # The EIKON dialog/control base classes every AVKON dialog derives from.
    # While these three were absent the whole CEikDialog base subobject of
    # every AVKON dialog stayed unconstructed: AVKON's own
    # CAknDialog::CAknDialog() called the local zero-return
    # CEikDialog::CEikDialog() stub, so CEikBorderedControl:: and
    # CCoeControl::'s constructors never ran, iCoeEnv/iWin/iFlags stayed
    # heap garbage, and the EIKON server alert (CEikServNotifyAlert :
    # CAknMessageQueryDialog, EIKSRVUI.CPP:969) faulted constructing its
    # sleeping-dialog window: CCoeControl::CreateWindowL read the garbage
    # iCoeEnv, the fresh RWindow copied a garbage session buffer and
    # RWindowBase::construct pushed it into RWsBuffer::WriteReplyWs --
    # #PF pid=27 cr2=0xf000d422 eip=0x012b0fcf (same bug family as the
    # CAknAppUiBase ord-218 stub).  EIKDLG imports avkon (and EIKCTL imports
    # eikcoctl, which does not import avkon): a provider is marked resident
    # before its own imports bind (e32load.cpp), so the cycle terminates.
    # Appended last, so no symbol already bound to an earlier provider
    # changes its ordinal.  Block count after this: EUSER + 20 = 21, still
    # under K_MAX_IMPORT_DLLS (24), so no demotion and no cap raise.
    ("eikdlg", UP / "uifw" / "EikStd" / "EABI" / "EIKDLGU.DEF"),
    ("eikctl", UP / "uifw" / "eikctl" / "EABI" / "EIKCTLU.DEF"),
    ("eikcoctl", UP / "uifw" / "EikStd" / "EABI" / "EIKCOCTLU.DEF"),
    # The genuine text engine (ETEXT.DLL, resident, built from ETEXTU.DEF).
    # Without this binding AVKON's CParaFormat::CParaFormat() / ~CParaFormat
    # and CParaFormatLayer::NewL(fmt,mask) / CCharFormatLayer::NewL(fmt,mask)
    # stayed zero-return stubs (obj/avkon_stubs.json), so every stack
    # CParaFormat aknutils.cpp:6396 / AknLayoutUtilsHelpers.cpp:256 declares
    # was left UNINITIALISED: the stub returns without touching the object,
    # iTabList(+4)/iParaBorderArray(+8) keep stack garbage, and the very
    # next VIRTUAL call into the genuine engine -- STATIC_CAST(CGlobalText*,
    # aEdwin->Text())->ApplyParaFormatL(&paraFormat,...), no import needed,
    # the vptr dispatches straight into resident ETEXT -- copied from that
    # garbage (PHASE-12 measured: #PF pid=27 cr2=0x6c206338 err=0x05
    # eip=0x01310765 = ETEXT CParaFormat::ParaBorder+0x1f rep movsl, chain
    # CRichTextIndex::ApplyParaFormatL -> CParaFormat::NewL -> CopyL ->
    # ParaBorder(EParaBorderTop), EikAppUiServerThread).  Same binding
    # eikctl/uikon already use; appended last so no already-bound ordinal
    # changes (measured block count: EUSER + resident providers = 20, under
    # the 24 cap).
    ("etext", TXTLOC / "textrendering" / "texthandling" / "eabi" /
     "ETEXTU.DEF"),
    # The genuine S60 font provisioning pair (PHASE-14).  Without these two
    # AVKON kept a whole font family as zero-returning local stubs
    # (obj/avkon_stubs.json): AknFontProvider::CreateFontFromMetrics (and its
    # siblings), every TAknFontSpecification constructor/setter/getter,
    # TAknFontId::IsEncodedFont / FontIdForStartupNormalFont and the
    # TAknFontProviderSuppliedMetrics accessors.  Measured crash chain:
    # EIKENV construction -> LafEnv::CreateSystemFontsL -> MatchFont ->
    # GetFontFromSystemArray -> CAknFontIdLayoutFont::NewL -> ConstructL ->
    # CAknLayoutFont::Update() -> TRAPD(SupplyFont()) -> the stubbed
    # AknFontProvider::CreateFontFromMetrics returned NULL WITHOUT leaving,
    # so Update() read iNonDynamicFont->Handle() through the NULL CFbsFont*
    # (#PF cr2=0x0000000c eip=0x0124fefe = CFbsFont::Handle()+0x6, +0xc is
    # the real iFbs member, not a vtable slot; pid 27 EIKSRVS and pid 31
    # BCTESTPANE, both in EIKENV construction).  Binding the genuine images
    # drops the stubs: FONTUTILS.DLL (uiresources fontsupport/fontutils,
    # FONTUTILSU.DEF) supplies TAknFontId/TAknFontSpecification/
    # TAknFontProviderSuppliedMetrics, FONTPROVIDER.DLL (fontsupport/
    # fontprovider, FONTPROVIDERU.DEF) supplies AknFontProvider::*.
    # Both are built by genuine/fontprovider/build_fontprovider.py and are
    # resident in genuine/build/; neither imports avkon, so no cycle.
    # Appended last so no symbol already bound to an earlier provider
    # changes its ordinal.  Measured block count after this: EUSER + 23
    # providers = 24, exactly KE32MaxImportDlls (the fit check allows it;
    # the next provider added would demote, not overflow).
    ("fontutils", UIRES / "fontsupport" / "fontutils" / "FontUtils" /
     "EABI" / "FONTUTILSU.DEF"),
    ("fontprovider", UIRES / "fontsupport" / "fontprovider" / "EABI" /
     "FONTPROVIDERU.DEF"),
    # The genuine Feature Manager client (FEATMGR.DLL, resident,
    # featmgru.def).  CAknEnv::InstallAknEnvAsExtensionL (aknenv.cpp:1386)
    # calls FeatureManager::InitializeLibL() exactly once when the avkon
    # extension installs, and FONTPROVIDER's genuine
    # FontProviderRequiredLangs then calls FeatureSupported -- which
    # __ASSERT_ALWAYSs on the client TLS (featmgr.cpp:90,
    # User::Panic("FeatMgr", ELibNotInitialized)) when InitializeLibL never
    # ran.  With InitializeLibL a zero-return stub the ph14 boot measured
    # exactly that panic, in both EIKSRVS's EikAppUiServerThread and
    # BCTESTPANE, right after EIKENV construction got past the ph13
    # null-deref site.  The genuine fail-closed path needs no server:
    # InitializeLibL succeeds with a disconnected session and
    # FeatureSupported answers EFalse, so no feature is invented.
    # Appended last; KE32MaxImportDlls went 24 -> 25 for this binding (see
    # variant/qemu_variant.h), so no earlier provider is demoted.
    ("featmgr", PDATA / "featuremgmt" / "featuremgr" / "eabi" /
     "featmgru.def"),
]


# The loader caps one image at KE32MaxImportDlls distinct provider DLLs and
# KE32MaxImportSlots total IAT slots (variant/qemu_variant.h, mirrored here as
# K_MAX_IMPORT_DLLS / K_MAX_IMPORT_SLOTS from tools/elf2e32.py and enforced
# again in pack_multi.pack).  AVKON binds EUSER plus up to 20 resident
# providers -- 21 blocks, under the cap of 24, so the next provider can still
# be added without demoting one or raising the cap.  The fit is computed
# at build time instead of being maintained as a hand-written stub list:
# every resident provider binds for real while the block/slot budget allows
# it, and only if a cap is exceeded are providers demoted to zero-return
# stubs (obj/avkon_stubs.json) -- fewest imported symbols first, never as a
# faked import.


def provider_images_resident():
    """Providers whose DLL actually exists in genuine/build/ (bindable)."""
    resident = set()
    for key, _ in PROVIDER_DEFS:
        if (OUT / f"{key.upper()}.DLL").exists():
            resident.add(key)
    return resident


def provider_tables():
    """[(provider, {symbol: ordinal})] for the resident providers, def order."""
    resident = provider_images_resident()
    return [(key, {n: o for o, n in gb.parse_def(deff)})
            for key, deff in PROVIDER_DEFS if key in resident]


def resolve_imports(undef, euser, providers):
    """Bind each undefined symbol to a provider: EUSER first, then def order.

    Anything no provider defines stays a zero-return stub, so a missing library
    can never turn into an import the loader would resolve to the wrong slot.
    """
    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":                        # libgcc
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
    return imports, stubs


def fit_provider_caps(undef, euser, providers):
    """Drop providers, fewest imported symbols first, until the image fits.

    Returns (imports, stubs, demoted) with demoted == [(provider, slots)] in
    demotion order (empty when the loader caps accommodate every provider).
    """
    keep = list(providers)
    demoted = []
    while True:
        imports, stubs = resolve_imports(undef, euser, keep)
        blocks = len({key for _, key, _ in imports})
        if blocks <= K_MAX_IMPORT_DLLS and len(imports) <= K_MAX_IMPORT_SLOTS:
            return imports, stubs, demoted
        slots = dict.fromkeys((key for key, _ in keep), 0)
        for _, key, _ in imports:
            if key in slots:
                slots[key] += 1
        victim = min(slots, key=lambda key: (slots[key], key))
        demoted.append((victim, slots[victim]))
        keep = [entry for entry in keep if entry[0] != victim]


# --- prefix header -----------------------------------------------------------
AVKON_PREFIX = IMPORTS / "avkon_prefix.h"

PREFIX_HEADER = """// avkon_prefix.h -- PORT GLUE, not upstream source.
//
// Force-included (-include) into every AvKon translation unit, the same role
// genuine/uikon/imports/uikon_prefix.h plays for the UIKON layer: the genuine
// sources were written against a finished epoc32/include and assume headers
// the tree keeps elsewhere (or does not ship at all) were already pulled in.
// Substitute declarations for absent libraries live in
// genuine/avkon/imports/inc; nothing here shadows a real tree header.
#ifndef __AK_AVKON_PREFIX_H__
#define __AK_AVKON_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

// UIKON layer (genuine/uikon/imports/uikon_prefix.h's declarations)
#include <babitflags.h>
#include <badesca.h>
#include <baerrhan.h>
#include <txtfrmat.h>
#include <frmtlay.h>
#include <vwsdef.h>
#include <viewclipartner.h>
#include <apadef.h>
#include <ecom.h>
#include <apparc.h>
#include <apacmdln.h>
#include <apgcli.h>
#include <apgtask.h>
#include <apgaplst.h>
#include <apgwgnam.h>
#include <apgicnfl.h>
#include <messagewindow.h>

// Cone's FEP interfaces: this workspace's cone COEINPUT.H carries only the
// forward declarations; coeaip.h (this chunk's substitute) completes them
// before any AvKon header references the classes.
#include <coeinput.h>
#include <coeaip.h>
#include <coefep.h>
#include <msaveobserver.h>
#include <bldvariant.hrh>

#endif // __AK_AVKON_PREFIX_H__"""


def stub_body(module, symbols):
    body = [f"/* Generated by genuine/avkon/build_avkon.py: link stubs for the\n"
            f"   symbols the genuine AvKon sources call but that no genuine\n"
            f"   object in this image and no resident provider defines -- the\n"
            f"   bodies live in libraries this tree does not ship as genuine\n"
            f"   DLLs yet.  One distinct, named symbol each, zero-returning;\n"
            f"   recorded in obj/{module}_stubs.json. */\n.section .text\n"]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def generate_mbg():
    """Seed the .mbg bitmap-enum registry from every EMbm name the genuine
    sources use, then write the substitutes.  The .mbg headers are generated
    on the reference platform from .bmp lists this tree does not carry."""
    names = set()
    for d in (AVKON / "src", AVKON / "inc"):
        for f in d.iterdir():
            if f.is_file() and f.suffix.lower() in (".cpp", ".h"):
                names |= set(re.findall(r"\bEMbm[A-Za-z0-9_]+",
                                        f.read_text(errors="replace")))
    # token-pasted NAME##_mask spellings the scan cannot see (the
    # __ADD_ICON_C__ macro in aknlistquerydialog.cpp)
    names |= {n + "_mask" for n in names if not n.endswith("_mask")}
    for n in names:
        MBG_FILES[mbg_for(n)].add(n)
    write_mbg_files()
    print("[avkon] mbg substitutes: "
          + ", ".join(f"{k} {len(v)}" for k, v in MBG_FILES.items()))


MBG_FILES = {"avkon.mbg": set(), "callstatus.mbg": set(),
             "smiley.mbg": set()}


def mbg_for(name):
    for prefix, mbg in (("avkon", "avkon.mbg"),
                        ("callstatus", "callstatus.mbg"),
                        ("smiley", "smiley.mbg")):
        if name.lower().startswith("embm" + prefix):
            return mbg
    return "avkon.mbg"


def write_mbg_files():
    """Rewrite every .mbg substitute wholesale from the name registry."""
    for mbg, syms in MBG_FILES.items():
        lines = [f"// Generated by genuine/avkon/build_avkon.py: substitute "
                 f"for the reference build's {mbg}\n"
                 f"// (bitmap-id enums; the bitmap bodies live in ROM and the\n"
                 f"// consumer, AknIcon, is a port stub in this tree).\n"
                 "enum TMbmIds\n{\n"]
        # rcomp's enum grammar has no trailing comma; C++ accepts one, so
        # always terminate the list with a comma-less entry
        # distinct sequential ids: the genuine sources switch() over these
        # values, so duplicates would be duplicate-case errors
        lines.append(",\n".join(f"    {sym} = {i}"
                                for i, sym in enumerate(sorted(syms))))
        lines.append("\n};\n")
        (IMPORTS / "inc" / mbg).write_text("".join(lines))


def add_embm_to_mbg(symbols):
    """Register EMbm identifiers into the .mbg substitutes and rewrite them."""
    if not symbols:
        return
    new = set()
    for sym in symbols:
        mbg = mbg_for(sym)
        if sym not in MBG_FILES[mbg]:
            MBG_FILES[mbg].add(sym)
            new.add(sym)
    if new:
        write_mbg_files()
        print(f"[avkon] mbg: added {len(new)} bitmap id(s)")


def generate_rsg():
    """Run the genuine host rcomp over the MMP's START RESOURCE blocks and
    link the generated .rsg compile-time headers into the casefold tree."""
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    srcdata = AVKON / "srcdata"
    incs = [f"-I{p}" for p in
            (srcdata,
             UP / "classicui_plat" / "avkon_localised_texts_api" / "loc",
             UP / "classicui_pub" / "avkon_localised_texts_api" / "loc",
             INC_GEN, IMPORTS / "inc",
             UIKON_IMPORTS_INC) if Path(p).is_dir()]

    def rcpp_and_rcomp(rss, stem):
        # rcomp has no preprocessor of its own: the reference build runs cpp
        # over the .rss first.  -P drops the #line markers, -C keeps comments
        # out of the way of the lexer.
        pp = OBJ / f"{stem}_pp.rss"
        rsc = OBJ / f"{stem}.rsc"
        rsg = OBJ / f"{stem}.rsg"
        # EMbm identifiers used only inside the .rss (not in src/inc) miss the
        # src-scan substitute; rcomp reports each as "Cannot convert ... to a
        # number", so feed them back into the .mbg, re-preprocess and retry.
        for _ in range(6):
            r = run("gcc", "-E", "-x", "c", "-P", *incs, str(rss), "-o", pp,
                    echo=False)
            if r.returncode:
                sys.stderr.write(r.stdout + r.stderr)
                raise SystemExit(f"[avkon] cpp pre-pass failed for {rss}")
            # one prescan covers every EMbm identifier the .rss and its
            # includes use (rcomp reports them one at a time otherwise)
            add_embm_to_mbg(set(re.findall(r"\bEMbm[A-Za-z0-9_]+",
                                           pp.read_text(errors="replace"))))
            r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}", echo=False)
            if not r.returncode:
                return rsg
            unknown = re.findall(
                r"Cannot convert \"(EMbm[A-Za-z0-9_]+)\" to a number",
                r.stdout + r.stderr)
            if not unknown:
                sys.stderr.write(r.stdout + r.stderr)
                raise SystemExit(f"[avkon] rcomp failed for {rss}")
            add_embm_to_mbg(set(unknown))
            print(f"[avkon] rcomp retry: added {sorted(set(unknown))} "
                  f"to avkon.mbg")
        raise SystemExit(f"[avkon] rcomp did not converge for {rss}")

    # eikctl.rsg first: avkon.rss includes it
    if not (INC_GEN / "eikctl.rsg").exists():
        rsg = rcpp_and_rcomp(EIKCTL_RSS, "eikctl")
        for alias in ("eikctl.rsg", "EIKCTL.rsg", "EIKCTL.RSG"):
            link = INC_GEN / alias
            if not link.exists() and not link.is_symlink():
                link.symlink_to(rsg.resolve())
        print(f"[avkon] rcomp EIKCTL.RSS -> eikctl.rsg")
    # eikcoctl.rsg: the EikStd coctl resource header, included by AvKon
    # sources; the EIKCOCTL image is not built in this tree yet, so generate
    # the .rsg from its genuine upstream .rss into this chunk's obj/ only.
    if not (INC_GEN / "eikcoctl.rsg").exists():
        rsg = rcpp_and_rcomp(UP / "uifw" / "uiklaf" / "resource" /
                             "EIKCOCTL.RSS", "eikcoctl")
        for alias in ("eikcoctl.rsg", "EIKCOCTL.rsg", "EIKCOCTL.RSG"):
            link = INC_GEN / alias
            if not link.exists() and not link.is_symlink():
                link.symlink_to(rsg.resolve())
        print(f"[avkon] rcomp EIKCOCTL.RSS -> eikcoctl.rsg")
    # eikcdlg.rsg: the EikStd dialog resource header, included by AvKon
    # sources; generate from its genuine upstream .rss into obj/ only.
    if not (INC_GEN / "eikcdlg.rsg").exists():
        rsg = rcpp_and_rcomp(UP / "uifw" / "EikStd" / "dlgsrc" /
                             "EIKDLG.RSS", "eikcdlg")
        for alias in ("eikcdlg.rsg", "Eikcdlg.rsg", "EIKCDLG.rsg",
                      "EIKCDLG.RSG"):
            link = INC_GEN / alias
            if not link.exists() and not link.is_symlink():
                link.symlink_to(rsg.resolve())
        print(f"[avkon] rcomp EIKDLG.RSS -> eikcdlg.rsg")
    for stem in RESOURCES:
        rss = srcdata / f"{stem}.rss"
        if not rss.exists():
            raise SystemExit(f"missing resource source: {rss}")
        rsg = rcpp_and_rcomp(rss, stem)
        # the .rsg header, plus the spellings the sources include it under
        for alias in (f"{stem}.rsg", f"{stem}.RSG", f"{stem.lower()}.rsg",
                      f"{stem.upper()}.RSG"):
            link = INC_GEN / alias
            if not link.exists() and not link.is_symlink():
                link.symlink_to(rsg.resolve())
        print(f"[avkon] rcomp {stem}.rss -> {rsg.name} "
              f"({rsg.stat().st_size} bytes)")


def build_include_tree(extra_scan_files=()):
    """Same casefold tree the aplist/appfw/uikon chunks build, AvKon dirs.

    extra_scan_files: the module's own .cpp sources -- their #include lines
    carry the exact header spellings the compile needs (the tree headers
    cannot know about "AknAppGrid.h" if they themselves say aknappgrid.h)."""
    for sub, dirs in CASEFOLD_DIRS.items():
        target_dir = INC_GEN / sub
        target_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if not srcdir.is_dir():
                raise SystemExit(f"missing include source dir: {srcdir}")
            for f in sorted(srcdir.iterdir(), key=lambda p: (p.name, str(p))):
                if f.is_file() and f.name.lower() not in OVERRIDE_NAMES:
                    files.append(f)
        # the uikon chunk's import headers carry the supersets of shared
        # headers (barsc/barsread/bautils/estor); link them under this chunk's
        # tree too so <barsc.h> keeps resolving to the same bytes.
        if UIKON_IMPORTS_INC.is_dir():
            for f in sorted(UIKON_IMPORTS_INC.iterdir(), key=lambda p: p.name):
                if f.is_file() and f.name.lower() not in OVERRIDE_NAMES:
                    files.append(f)
        for f in files:
            # claim the exact spelling AND the lowercase spelling per file, in
            # list order, so a genuine component header (AARCH/inc APGCLI.H)
            # wins <apgcli.h> over a later substitute (uikon/imports/inc
            # apgcli.h); a differently-cased twin earlier in the list keeps
            # its exact name.
            link = target_dir / f.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(f.resolve())
            link = target_dir / f.name.lower()
            if not link.exists() and not link.is_symlink():
                link.symlink_to(f.resolve())
        for f in files:
            # first-letter variants: the AvKon sources spell the same header
            # as AknViewAppUi.h, aknViewAppUi.h, AKNVIEWAPPUI.H ...
            for alias in (f.name.lower(), f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix,
                          f.stem.upper() + f.suffix.upper(),
                          f.stem[0].lower() + f.stem[1:] + f.suffix,
                          f.stem[0].upper() + f.stem[1:] + f.suffix,
                          f.stem[0].lower() + f.stem[1:].lower() + f.suffix,
                          f.stem[0].upper() + f.stem[1:].upper() + f.suffix):
                link = target_dir / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())
        # Mechanical guessing cannot cover every spelling ("AknDef.h" vs
        # "akndef.h"); the genuine headers themselves contain every spelling
        # actually used, so scan their #include lines and link each referenced
        # spelling that is missing to the file whose folded name matches.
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
                if "/" in name:
                    continue
                if (target_dir / name).exists():
                    continue
                link = byfold.get(name.lower())
                if link is not None:
                    alias = target_dir / name
                    if not alias.exists() and not alias.is_symlink():
                        alias.symlink_to(link.resolve())
    # <../ecom/ecom.h> (akncompaif.inl) resolves relative to the include
    # root's PARENT: avkon/ecom/ecom.h -> the casefold tree's ecom/ecom.h
    ecom = HERE / "ecom"
    ecom.mkdir(parents=True, exist_ok=True)
    ecomh = ecom / "ecom.h"
    if not ecomh.exists() and not ecomh.is_symlink():
        ecomh.symlink_to(INC_GEN / "ecom" / "ecom.h")
    # <gfxtranseffect/gfxtranseffect.h> is the graphics-effects include prefix
    # for GfxTransEffect.h (lafagnosticuifoundation/graphicseffects).
    sub = INC_GEN / "gfxtranseffect"
    sub.mkdir(parents=True, exist_ok=True)
    gfx = sub / "gfxtranseffect.h"
    if not gfx.exists() and not gfx.is_symlink():
        src = UP / "lafagnosticuifoundation" / "graphicseffects" / \
            "inc" / "GfxTransEffect.h"
        if src.exists():
            gfx.symlink_to(src.resolve())


def includes_for():
    incs = [INC_GEN, IMPORTS / "inc", UIKON_IMPORTS_INC, GFX_IMPORTS()] + \
        list(gb.GENUINE_INCLUDES)
    return incs


def GFX_IMPORTS():
    p = PORT / "genuine" / "gdi" / "imports" / "inc"
    return p if p.is_dir() else INC_GEN


def compile_all(sources, incs, defines):
    """Compile every source, continuing past individual failures so one bad
    header set does not hide the rest; returns (objs, failures)."""
    objs, failures = [], []
    # -Wno-narrowing: the genuine sources brace-initialise TUid-style
    # 32-bit constants; C++11 makes the unsigned->TInt32 narrowing an error
    # that gcc's -w does not cover.  -fpermissive: the genuine headers use
    # the pre-C++11 "extra qualification" member spelling (CEikEdwin::...).
    flags = list(gb.COMPILE_FLAGS) + ["-Wno-narrowing", "-fpermissive"]
    # aknnavi.cpp/aknnavide.cpp use genuine dynamic_cast; -fno-rtti forbids
    # it.  Those two units compile with RTTI so the cast keeps its genuine
    # semantics (their base-class typeinfo references resolve to the same
    # substitute-base-class trade-off the import stubs document).
    for i, src in enumerate(sources):
        obj = OBJ / f"avkon_{src.stem}_{i}.o"
        file_flags = list(flags)
        if src.name.lower() in RTTI_SOURCES:
            file_flags = [f for f in file_flags if f != "-fno-rtti"] + ["-frtti"]
        cmd = ["g++"] + file_flags
        cmd += ["-include", str(AVKON_PREFIX)]
        cmd += [f"-I{i}" for i in incs]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
        print(f"[avkon] compile {src.name}", flush=True)
        r = run(*cmd, echo=False)
        if r.returncode:
            failures.append((src, r.stdout + r.stderr))
            if obj.exists():
                obj.unlink()
        else:
            objs.append(obj)
    return objs, failures


def run(*args, **kw):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout + r.stderr)
    return r


def build_module(compile_only=False):
    sources = parse_mmp_sources(MODULE_MMP, MMP_DEFAULT_MACROS)
    if not sources:
        raise SystemExit("avkon.mmp yielded no SOURCE list")
    srcdir = AVKON / "src"
    # the MMP is spelled case-insensitively on the reference platforms; resolve
    # through the directory's real names, not blind concatenation
    byname = {f.name.lower(): f for f in srcdir.iterdir() if f.is_file()}
    srcs = []
    for s in sources:
        p = byname.get(s.lower())
        if p is None:
            raise SystemExit(f"missing source: {srcdir}/{s}")
        srcs.append(resolve_source(s.lower(), p))
    # port import stubs (this chunk's own, plus nothing else -- every
    # non-genuine symbol that survives lives here)
    stub_srcs = sorted(IMPORTS.glob("*.cpp"))
    srcs += stub_srcs

    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES) + sorted(MMP_DEFAULT_MACROS)
    AVKON_PREFIX.write_text(PREFIX_HEADER)

    objs, failures = compile_all(srcs, incs, defines)
    if failures:
        for src, out in failures:
            sys.stderr.write(f"\n=== FAIL {src} ===\n{out[-3000:]}\n")
        raise SystemExit(f"[avkon] {len(failures)} source(s) failed to compile")
    print(f"[avkon] compiled {len(srcs)} translation units")

    undef = base.undefined_in(objs) - base.defined_symbols(objs)
    euser = {name: ordinal for ordinal, name in
             gb.parse_def(EKA / "bx86gcc" / "euseru.def")}
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, stubs, demoted = fit_provider_caps(undef, euser,
                                                provider_tables())
    for key, slots in demoted:
        print(f"[avkon] demoted provider {key} ({slots} slot(s)) to stubs: "
              f"loader caps KE32MaxImportDlls={K_MAX_IMPORT_DLLS} / "
              f"KE32MaxImportSlots={K_MAX_IMPORT_SLOTS}")
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
    print(f"[avkon] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    if compile_only:
        for s in stubs[:40]:
            print(f"    stub {s}")
        if len(stubs) > 40:
            print(f"    ... and {len(stubs) - 40} more")
        return None

    exports = base.def_entries(MODULE_DEF)
    # AVKONU.def also exports multiple-inheritance vtable thunks (_ZThn.._/
    # _ZThv.._ and their _ZTv.._ cousins). The g++ build lays vtables out at
    # its own offsets, so the def-named thunk symbols do not exist here; the
    # slots are filled positionally with traps, exactly like the RTTI
    # objects the base policy covers (callers reach the real functions
    # through their own vtables, never through these export slots).
    trap_prefixes = base.NO_SOURCE_TRAP_PREFIXES + ("_ZTh", "_ZTv")
    defined = base.defined_symbols(objs)
    missing = [(o, n, ab) for o, n, ab in exports if n not in defined]
    traps = [(o, n, ab) for o, n, ab in missing
             if ab or n.startswith(trap_prefixes)]
    fatal = [(o, n, ab) for o, n, ab in missing
             if not ab and not n.startswith(trap_prefixes)]

    extra_objs = []
    if fatal:
        # Symbols with a genuine body in this image that the def names but
        # which the -fno-rtti/-fshort-wchar toolchain spells differently are
        # handled by export_map below; anything else is a real gap.
        raise SystemExit(f"[avkon] {len(fatal)} def exports have no "
                         f"implementing symbol and no trap policy, e.g. "
                         f"{[(o, n) for o, n, _ in fatal[:12]]}")

    if traps:
        body = ["/* Generated by genuine/avkon/build_avkon.py: unimplemented\n"
                "   genuine export slots (ABSENT or RTTI/vtable objects this\n"
                "   -fno-rtti build cannot emit). */\n.section .text\n"]
        seen = set()
        for ordinal, exp, _ in traps:
            if exp in seen:
                continue
            seen.add(exp)
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / "avkon_traps.S", "".join(body)))
    (OBJ / "avkon_traps.json").write_text(json.dumps(
        {"module": "avkon", "def": str(MODULE_DEF),
         "trapped": [{"ordinal": o, "name": n, "absent": ab}
                     for o, n, ab in traps]}, indent=1) + "\n")
    print(f"[avkon] {len(traps)} export slot(s) trapped "
          f"({len(exports) - len(traps)} implement a genuine body)")

    # The trap object already defines every trapped export
    # name; a symbol must not be defined by both
    # avkon_traps.o and avkon_stubs.o.
    trap_names = {n for _, n, _ in traps}
    stubs = [s for s in stubs if s not in trap_names]
    stub_obj = write_asm(OBJ / "avkon_stubs.S", stub_body("avkon", stubs))
    (OBJ / "avkon_stubs.json").write_text(json.dumps(
        {"module": "avkon", "stubs": stubs}, indent=1) + "\n")

    pad = OBJ / "avkon_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / "avkon_export_pad.o"
    if run("gcc", "-m32", "-c", pad, "-o", pad_obj).returncode:
        raise SystemExit("[avkon] export pad asm failed")

    entry_obj = write_asm(OBJ / "avkon_entry.S", base.ENTRY_STUB)
    thunk_body = ["/* Generated by genuine/avkon/build_avkon.py: PE2 import "
                  "thunks, one per import slot. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / "avkon_thunks.S", "".join(thunk_body))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[avkon] {len(blocks)} provider blocks exceed "
                         f"KE32MaxImportDlls={K_MAX_IMPORT_DLLS}: "
                         f"{[b[0] for b in blocks]} (the demotion in "
                         f"fit_provider_caps missed one)")
    for key, ords in blocks:
        print(f"[avkon] import block {key}: {len(ords)} slot(s)")

    script = HERE / "link_dll_avkon.ld"
    all_objs = [entry_obj] + objs + [thunk_obj, stub_obj, pad_obj] + extra_objs

    pass1 = OBJ / "avkon_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit("[avkon] pass1 link failed")

    iat_start = (base.text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[avkon] text end {base.text_end(pass1):#x} -> IAT at "
          f"{iat_start:#x} ({len(imports)} slots / {len(blocks)} provider(s))")

    elf = OBJ / "avkon.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit("[avkon] final link failed")

    symbols = base.elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp, _ in exports:
        if exp not in symbols:
            raise SystemExit(f"[avkon] export {ordinal} {exp!r} has no ELF "
                             f"symbol (not implemented, not trapped)")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[avkon] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit("[avkon] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=MODULE_UID3))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, MODULE_UID2,
                     MODULE_UID3,
                     uid_checksum(KDynamicLibraryUidValue, MODULE_UID2,
                                  MODULE_UID3))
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

    out = OUT / "AVKON.DLL"
    out.write_bytes(blob)
    print(f"[avkon] exports={len(targets)} dir at code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def write_asm(path, text):
    path.write_text(text)
    obj = Path(str(path).replace(".S", ".o"))
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    srcs = parse_mmp_sources(MODULE_MMP, MMP_DEFAULT_MACROS)
    srcfiles = [AVKON / "src" / s for s in srcs if (AVKON / "src" / s).exists()]
    # case-insensitive source spellings resolve through the real dir
    byname = {f.name.lower(): f for f in (AVKON / "src").iterdir()
              if f.is_file()}
    srcfiles = [resolve_source(s.lower(), byname[s.lower()]) for s in srcs]
    generate_mbg()
    build_include_tree(srcfiles)
    generate_rsg()
    out = build_module(args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[avkon] e32read rejected {out}")
        print(f"[avkon] e32read: OK")
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
