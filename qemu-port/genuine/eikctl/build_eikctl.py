#!/usr/bin/env python3
"""build_eikctl.py -- build the GENUINE S60 UI control DLLs as PE2 E32 images.

Two images, compiled from the unmodified upstream MMP source sets (read-only):

  eikctl.mmp   (uifw/eikctl/group)   -> EIKCTL.DLL   UID 0x1000008D/0x1000489C
                                       17 sources from ../src, 700 exports from
                                       EABI/EIKCTLU.DEF
  EIKCOCTL.MMP (uifw/EikStd/coctlsrc) -> EIKCOCTL.DLL UID 0x1000008D/0x1000489E
                                       ~89 sources from ../coctlsrc, 2006 exports
                                       from EABI/EIKCOCTLU.DEF

These sit between UIKON and AVKON.  Conventions are the proven genuine-source
pipeline (tools/genuine_build.py + genuine/aplist/build_aplist.py + the
genuine/avkon/build_avkon.py casefold/imports/two-pass-link recipe): casefold
include tree, g++ with gb.GENUINE_DEFINES/COMPILE_FLAGS, positional genuine EABI
export tables, PE2 packing with one import block per resident provider via
pack_multi.pack(), and e32read.py validation.  Libraries named by the MMP whose
genuine image is not resident become zero-returning port stubs whose source and
manifest live ONLY under genuine/eikctl/imports/ and obj/.

Usage (from qemu-port/):
  python3 genuine/eikctl/build_eikctl.py
  python3 genuine/eikctl/build_eikctl.py --module=eikctl --module=eikcoctl
  python3 genuine/eikctl/build_eikctl.py --compile-only
"""
import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/eikctl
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
EIKCTL = UPUI / "eikctl"
EIKSTD = UPUI / "EikStd"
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
    "eikctl": {
        "uid2": 0x1000008D,
        "uid3": 0x1000489C,
        "mmp": EIKCTL / "group" / "eikctl.mmp",
        "def": EIKCTL / "EABI" / "EIKCTLU.DEF",
        "srcdir": EIKCTL / "src",
    },
    "eikcoctl": {
        "uid2": 0x1000008D,
        "uid3": 0x1000489E,
        "mmp": EIKSTD / "coctlsrc" / "EIKCOCTL.MMP",
        "def": EIKSTD / "EABI" / "EIKCOCTLU.DEF",
        "srcdir": EIKSTD / "coctlsrc",
        # The genuine eikspane.cpp uses the RD_FULLSCREEN_WALLPAPER layer
        # enumerators in its code, so the reference feature macro must be on.
        "defines": ["RD_FULLSCREEN_WALLPAPER", "RD_SCALABLE_UI_V2"],
        # PHASE-11 observation glue: bisect prints on the CEikEdwin construct
        # path where the EIP=1 wild call fires (patched/EIKEDWIN.CPP is the
        # genuine source plus RDebug::Printf lines only).
        "source_override": {"EIKEDWIN.CPP": HERE / "patched" / "EIKEDWIN.CPP"},
    },
}

# No macros are defined for either MMP: RD_UI_TRANSITION_EFFECTS_LIST is off,
# so aknlistloadertfx.lib is excluded by the parser itself.
INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[>"]')

# Extra reasons a genuine export slot has no body in a -fno-rtti, substitute-
# base-class build.  Kept identical to the accept-list the uikon test uses.
TRAP_PREFIXES = base.NO_SOURCE_TRAP_PREFIXES + ("_ZTh", "_ZTv")

# --- casefold include tree --------------------------------------------------
# epoc32/include layout rebuilt as a symlink tree from the genuine upstream
# headers; the eikctl/EikStd component inc/src dirs are included alongside the
# UIKON/AVKON dirs their sources were written against.
CASEFOLD_DIRS = {
    "": [
        EIKCTL / "inc", EIKCTL / "src", EIKCTL / "EABI",
        EIKSTD / "coctlinc", EIKSTD / "coctlsrc", EIKSTD / "EABI",
        UPUI / "inc",
        AVKON / "inc", AVKON / "animdllinc", AVKON / "akncompamode" / "inc",
        AVKON / "notifinc", AVKON / "srcdata", AVKON / "CenRep",
        UIKON / "coreinc", UIKON / "srvinc", UIKON / "coresrc", UIKON / "srvsrc",
        CONE / "inc", CONE / "src",
        UILAF / "inc", UILAF / "resource", UPUI / "uiklaf" / "inc",
        GUL / "gulinc", GUL / "tulinc",
        UP / "lafagnosticuifoundation" / "bmpanimation" / "inc",
        UP / "lafagnosticuifoundation" / "graphicseffects",
        UPUI / "EikStd" / "dlginc", UPUI / "EikStd" / "srvuiinc",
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
        TXTLOC / "textandlocutils" / "jplangutil" / "inc",
        # genuine font headers read-only from the other chunks; the store
        # surface stays the uikon/gdi substitutes (the genuine S32FILE.H pulls
        # in a store implementation this tree does not carry).
        TXTLOC / "fontservices" / "fontstore" / "inc",
        OSSRV / "genericservices" / "s60compatibilityheaders" /
            "commonengine" / "inc",
        APPSUP / "appfw" / "viewserver" / "inc",
        APPSUP / "appfw" / "apparchitecture" / "inc",
        APPUTILS, APMIME, ECOM_INC,
        IMPORTS / "inc",
    ],
    "graphics/openfont": [
        TXTLOC / "fontservices" / "fontstore" / "inc", IMPORTS / "inc"],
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
}

OVERRIDE_NAMES = {"barsc.h", "barsread.h", "bautils.h", "estor.h"}

# Genuine-header pins -- the build_uikon.py HEADER_PINS mapping, reused
# verbatim.  ESTOR.DLL is a resident genuine image, so every header of the
# stream/persistent-store family this chunk's sources compile against must
# be the genuine persistentdata ones.  The Nov-26 substitutes still linked
# here (imports/inc/s32strm.h, imports/inc/s32mem.h) predate the genuine
# store: their RWriteStream declares neither TRead/TWrite nor the
# MExternalizer<TStreamRef> constructor, so the genuine S32FILE.H/S32FILE.INL
# already reachable through the casefold tree fail to compile against them
# (the 19-source pre-existing chunk build failure).  Pinning replaces the
# substitutes with symlinks to the genuine headers; the retired shims are
# renamed <name>.shim-retired, never deleted.
HEADER_PINS = {
    "s32std.h": PDATA / "persistentstorage" / "store" / "INC" / "S32STD.H",
    "s32std.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32STD.INL",
    "s32strm.h": PDATA / "persistentstorage" / "store" / "INC" / "S32STRM.H",
    "s32strm.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32STRM.INL",
    "s32stor.h": PDATA / "persistentstorage" / "store" / "INC" / "S32STOR.H",
    "s32stor.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32STOR.INL",
    "s32buf.h": PDATA / "persistentstorage" / "store" / "INC" / "S32BUF.H",
    "s32buf.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32BUF.INL",
    "s32share.h": PDATA / "persistentstorage" / "store" / "INC" / "S32SHARE.H",
    "s32share.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32SHARE.INL",
    "s32page.h": PDATA / "persistentstorage" / "store" / "INC" / "S32PAGE.H",
    "s32page.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32PAGE.INL",
    "s32mem.h": PDATA / "persistentstorage" / "store" / "INC" / "S32MEM.H",
    "s32mem.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32MEM.INL",
    "s32file.h": PDATA / "persistentstorage" / "store" / "INC" / "S32FILE.H",
    "s32file.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32FILE.INL",
    "s32filebufsize.h": PDATA / "persistentstorage" / "store" / "INC" /
        "S32FILEBUFSIZE.H",
}

UIKON_IMPORTS_INC = PORT / "genuine" / "uikon" / "imports" / "inc"
AVKON_IMPORTS_INC = PORT / "genuine" / "avkon" / "imports" / "inc"
AVKON_INC_GEN = PORT / "genuine" / "avkon" / "inc"
GFX_IMPORTS_INC = PORT / "genuine" / "gdi" / "imports" / "inc"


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
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" /
     "EComu.def"),
    ("estor", PDATA / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("centralrepository", PDATA / "persistentstorage" / "centralrepository" /
     "eabi" / "CENTRALREPOSITORYU.DEF"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
    # The EikStd coctlsrc control bases EIKCTL's own classes derive from.
    # While absent, EIKCTL kept zero-return stubs for the coctlsrc bodies
    # (CEikBorderedControl::CEikBorderedControl() and its TGulBorder
    # overload among them), so any EIKCTL/EIKDLG/AVKON dialog whose
    # constructor chain crosses into EIKCOCTL never constructed its
    # CCoeControl base -- iCoeEnv stayed garbage and the EIKON server
    # alert's window creation faulted (#PF cr2=0xf000d422, same family as
    # the AVKON CEikDialog stub).  EIKCOCTL imports no eikctl symbol, so
    # no cycle; appended last so no already-bound ordinal changes.
    ("eikcoctl", EIKSTD / "EABI" / "EIKCOCTLU.DEF"),
    # The S60 control base under EIKCOCTL's own classes: coctlsrc's
    # CEikBorderedControl derives from CAknControl (AvKon), whose constructor
    # chains down to CCoeControl::CCoeControl() -- the one that stores
    # iCoeEnv.  While avkon was absent here that ctor was a zero-return stub,
    # so every EIKCTL/EIKDLG/AVKON dialog constructing through
    # CEikBorderedControl kept a garbage iCoeEnv and the EIKON server alert
    # faulted reading iEikonEnv->EikAppUi() (cr2=0xf000e9af in
    # MObjectProvider::FindParent from CCoeControl::SetMopParent, called by
    # CEikDialog::CEikDialog).  AVKON already imports eikctl/eikcoctl; a
    # provider is marked resident before its own imports bind (e32load.cpp),
    # so the cycle terminates.  Appended last so no bound ordinal changes.
    ("avkon", AVKON / "EABI" / "AVKONU.def"),
    # CdlEngine: the generated AknLayoutScalable_* wrappers compiled into
    # EIKCOCTL (eikcba.cpp, eikspane.cpp, AknButton.cpp, ... all call
    # CdlEngine::GetFunction(TUid,TInt), and eikcba.cpp also
    # CustomisationInstance(TUid)) were left zero-returning stubs, so every
    # wrapper called through EAX=0 and the alert-dialog CBA construction
    # died with Exc 06 (call into the 0xA0000 VGA window) -> KERN-EXEC 3 in
    # EIKSRVS::EikAppUiServerThread.  CDLENGINE.DLL is resident in
    # genuine/build/ and loads before EIKCOCTL in the guest (pulled in by the
    # AKNSKINS/EIKDLG chain), so binding it as a provider is cycle-free.
    # Ordinals come from the same distribution def the cdlengine chunk builds
    # with (upstream layouts/cdl/CdlEngine/EABI/CdlEngineU.DEF), matching
    # genuine/aknlayout2scalable/imports/cdlengine_provider.def.
    ("cdlengine", HERE / "imports" / "cdlengine_provider.def"),
    # The genuine text engine (ETEXT.DLL, resident, built from ETEXTU.DEF):
    # without this binding CEikEdwin::CreateTextAndLayoutL's
    # CGlobalText::NewL (ETEXTU.DEF @61) resolved to a zero-returning stub,
    # returned NULL, and every later virtual call through the null text
    # object loaded its "vtable" from the port's readable zero page
    # (PHASE-11 measured: globalText=00000000 vt=07766e38, then a virtual
    # call landed on EIP=00000001 -> KERN-EXEC 3 in EikAppUiServerThread).
    # CParaFormat::NewLC (@77) and CGlobalText::SetGlobal* come with it.
    # Same binding uikon already uses; appended last so no already-bound
    # ordinal changes (both images stay under KE32MaxImportDlls).
    ("etext", TXTLOC / "textrendering" / "texthandling" / "eabi" / "ETEXTU.DEF"),
    # The genuine S60 font provisioning pair (PHASE-14; same images and the
    # same fix note as genuine/avkon/build_avkon.py:PROVIDER_DEFS).  EIKCOCTL
    # keeps four zero-returning local stubs without them
    # (obj/eikcoctl_stubs.json): AknFontProvider::HasBaselineCorrection /
    # FontProviderIndexFromFontSpec / MinimumBaselineDeltaForDescriptor and
    # TAknFontSpecification::IsOutlineEffectOn, all on the control text-draw
    # path.  Both genuine images are resident in genuine/build/ (built by
    # genuine/fontprovider/build_fontprovider.py) and import no eikctl or
    # eikcoctl symbol, so no cycle; appended last so no already-bound
    # ordinal changes.
    ("fontutils", UIRES / "fontsupport" / "fontutils" / "FontUtils" /
     "EABI" / "FONTUTILSU.DEF"),
    ("fontprovider", UIRES / "fontsupport" / "fontprovider" / "EABI" /
     "FONTPROVIDERU.DEF"),
    # The genuine Feature Manager client, same binding AVKON takes
    # (PHASE-14): EIKCOCTL's EIKCOLIB.CPP calls
    # FeatureManager::InitializeLibL/FeatureSupported, and FONTPROVIDER's
    # genuine FontProviderRequiredLangs panics "FeatMgr" ELibNotInitialized
    # if no InitializeLibL ran first (FEATMGR client TLS assert).  EIKCOCTL
    # loads after AVKON has already installed the extension and initialised
    # the client, and InitializeLibL is ref-counted, so binding it here is
    # cycle-free and idempotent.  Appended last so no earlier ordinal moves.
    ("featmgr", PDATA / "featuremgmt" / "featuremgr" / "eabi" /
     "featmgru.def"),
    # The genuine text layout engine (FORM.DLL, resident, built from
    # textformatting/eabi/FORMU.DEF by genuine/etext/build_etext.py; same fix
    # shape as the etext binding above).  CTextLayout/CTextView live in FORM,
    # not ETEXT: while FORM was unbound here build_eikctl.py zero-stubbed the
    # family (obj/eikcoctl_stubs.json kept 75 of them), so CEikEdwin::
    # CreateLayoutL stored the NULL return of the stubbed CTextLayout::NewL
    # (MLayDoc*,TInt) into iLayout and faulted reading iLayout+0x74 (boot
    # ph19a: near-NULL cr2=0x74, eip=CEikEdwin::CreateLayoutL+0x3d).  FORM
    # imports no eikctl/eikcoctl symbol, so no cycle; appended last so no
    # already-bound ordinal changes.
    ("form", TXTLOC / "textrendering" / "textformatting" / "eabi" /
     "FORMU.DEF"),
]


# The kernel accepts at most KE32MaxImportDlls=24 PE2 provider blocks per image
# (variant/qemu_variant.h; it was 9 once, and this hand list froze at that
# number).  EIKCTL binds the resident providers below; the remainder
# (estor, centralrepository, apgrfx, ...) resolve to port stubs instead.
# EUSER is one of them.  eikcoctl is required, not optional: EIKCTL's own
# classes (CEikBorderedControl among them) have their bodies in the EikStd
# coctlsrc image, and without the binding every dialog chain crossing
# EIKCTL -> EIKCOCTL skipped its CCoeControl construction.
ACTIVE_PROVIDERS = {"euser", "gdi", "bitgdi", "fbscli", "ws32", "bafl",
                    "apparc", "cone", "eikcore", "eikcoctl", "avkon",
                    "cdlengine", "centralrepository", "etext",
                    "fontutils", "fontprovider", "featmgr", "form"}


def provider_images_resident():
    return {key for key, _ in PROVIDER_DEFS
            if key in ACTIVE_PROVIDERS and (OUT / f"{key.upper()}.DLL").exists()}


# --- prefix header ----------------------------------------------------------
PREFIX = IMPORTS / "eikctl_prefix.h"
PREFIX_HEADER = """// eikctl_prefix.h -- PORT GLUE, not upstream source.
// Force-included (-include) into every EIKCTL/EIKCOCTL translation unit, the
// same role genuine/uikon/imports/uikon_prefix.h and avkon_prefix.h play for
// their layers: the genuine sources assume a finished epoc32/include.
#ifndef __AK_EIKCTL_PREFIX_H__
#define __AK_EIKCTL_PREFIX_H__
#include <e32std.h>
#include <e32base.h>
#include <babitflags.h>
#include <badesca.h>
#include <baerrhan.h>
#include <mparser.h>
#include <barsread.h>
#include <barsc.h>
#include <bautils.h>
#include <txtfrmat.h>
#include <frmtlay.h>
#include <txtrich.h>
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
#include <fepbase.h>
#include <coeaip.h>              // Cone's FEP-aware editor interfaces

// The genuine APPARC.H in this tree does not declare MSaveObserver, but the
// genuine EIKDOC.H derives CEikDocument from it.  uikon's apparc substitute
// has the type, yet forcing that header in would shadow the genuine APPARC
// APIs the rest of this layer uses; declare the one nested type up front.
class MSaveObserver
    {
public:
    enum TSaveType { ESave = 0, EAutoSave, EExitSave };
    virtual void SaveL(TSaveType aSaveType) = 0;
    };

// Feature-manager UIDs used by the list boxes (Japanese/Chinese variants);
// featurevariant.h is not part of this workspace's package set.
const TInt KFeatureIdJapanese = 0x102831E4;
const TInt KFeatureIdChinese  = 0x102831E5;
const TInt KFeatureIdPenSupport = 0x102831E6;
const TInt KFeatureIdUiTransitionEffects = 0x102831E7;

#include <s32stor.h>
#endif
"""


def stub_body(module, symbols):
    body = [f"/* Generated by genuine/eikctl/build_eikctl.py: zero-returning\n"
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
def apply_header_pins():
    """Retire substitute headers for the pinned names (rename to
    <name>.shim-retired) and symlink the genuine headers in their place.
    The 'imports/inc wins' pass at the end of build_include_tree then
    propagates every pin into INC_GEN, so the whole store family the
    sources see is genuine and self-consistent."""
    for name, src in HEADER_PINS.items():
        link = IMPORTS / "inc" / name
        if link.is_file() and not link.is_symlink():
            link.rename(link.with_name(name + ".shim-retired"))
        if not link.exists() and not link.is_symlink() and src.exists():
            link.symlink_to(src.resolve())


def build_include_tree(extra_scan_files=()):
    # Genuine store-header pins first: the casefold pass below and the
    # 'imports/inc wins' pass at the end must both see the pinned files.
    apply_header_pins()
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
    # generated bytes read-only, mirrored into this chunk's tree.
    for src_dir in (PORT / "genuine" / "avkon" / "obj", AVKON_INC_GEN, OBJ):
        if not src_dir.is_dir():
            continue
        for f in src_dir.iterdir():
            if f.is_file() and f.suffix.lower() in (".rsg", ".mbg"):
                for alias in (f.name, f.name.lower()):
                    link = INC_GEN / alias
                    if not link.exists() and not link.is_symlink():
                        link.symlink_to(f.resolve())
    # OPENFONT.H's split-header includes spell several font headers with a
    # graphics/ prefix; mirror the genuine fontstore headers there too.
    fontstore = TXTLOC / "fontservices" / "fontstore" / "inc"
    if fontstore.is_dir():
        gdir = INC_GEN / "graphics"
        gdir.mkdir(parents=True, exist_ok=True)
        for f in sorted(fontstore.iterdir()):
            if not f.is_file():
                continue
            for alias in (f.name, f.name.lower()):
                link = gdir / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())
    # Genuine tagma/tagma_internal name TOpenFontSpec: the gdi chunk's
    # openfont.h substitute omits it, while avkon already repointed its tree
    # at the genuine fontstore header.  Do the same here for every spelling.
    openfont = TXTLOC / "fontservices" / "fontstore" / "inc" / "OPENFONT.H"
    if openfont.exists():
        for alias in ("openfont.h", "OPENFONT.H"):
            link = INC_GEN / alias
            if link.is_symlink() or link.exists():
                link.unlink()
            link.symlink_to(openfont.resolve())
    # Every header this chunk owns in imports/inc wins over the copies the
    # avkon/uikon generated trees mirror: force exact and folded spellings.
    for f in sorted((IMPORTS / "inc").iterdir()):
        if not f.is_file():
            continue
        for alias in (f.name, f.name.lower()):
            link = INC_GEN / alias
            if link.is_symlink() or link.exists():
                link.unlink()
            link.symlink_to(f.resolve())
    gfx = INC_GEN / "gfxtranseffect" / "gfxtranseffect.h"
    gfx.parent.mkdir(parents=True, exist_ok=True)
    if not gfx.exists() and not gfx.is_symlink():
        src = UP / "lafagnosticuifoundation" / "graphicseffects" / "inc" / \
            "GfxTransEffect.h"
        if src.exists():
            gfx.symlink_to(src.resolve())


def includes_for():
    incs = [INC_GEN, IMPORTS / "inc", UIKON_IMPORTS_INC]
    # the gdi chunk's stream/file-store substitutes must win over AVKON's
    # generated tree (which mirrors genuine S32FILE.H with dependencies the
    # UI control layer does not carry).
    if GFX_IMPORTS_INC.is_dir():
        incs.append(GFX_IMPORTS_INC)
    incs += [AVKON_IMPORTS_INC, AVKON / "inc"]
    return incs + list(gb.GENUINE_INCLUDES)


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


RTTI_SOURCES = {"eikcba.cpp"}   # genuine source uses dynamic_cast in two places


def compile_all(sources, incs, defines, module):
    objs, failures = [], []
    # -Wno-narrowing: genuine TUid brace-initialisers narrow unsigned constants.
    # -fpermissive: a few genuine headers (EIKEDWIN.H) carry an extra class
    # qualification that older SDK compilers accepted.
    flags = list(gb.COMPILE_FLAGS) + ["-Wno-narrowing", "-fpermissive"]
    for i, src in enumerate(sources):
        obj = OBJ / f"{module}_{src.stem}_{i}.o"
        sflags = flags + (["-frtti"] if src.name.lower() in RTTI_SOURCES else [])
        cmd = ["g++"] + sflags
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
    # Port-owned overrides (build_uikon.py source_override pattern): a genuine
    # source copied into this chunk's patched/ dir so observation glue can be
    # compiled in without writing into read-only upstream-symbian/.
    overrides = {k.lower(): v for k, v in info.get("source_override", {}).items()}
    srcs = []
    for s in sources:
        p = overrides.get(s.lower()) or byname.get(s.lower())
        if p is None:
            raise SystemExit(f"[{module}] missing source: {srcdir}/{s}")
        srcs.append(p)
    srcs += sorted(IMPORTS.glob("*.cpp"))

    incs = includes_for()
    defines = list(gb.GENUINE_DEFINES) + list(info.get("defines", []))
    PREFIX.write_text(PREFIX_HEADER)

    objs, failures = compile_all(srcs, incs, defines, module)
    if failures:
        for src, out in failures:
            sys.stderr.write(f"\n=== FAIL {src} ===\n{out[-3500:]}\n")
        raise SystemExit(f"[{module}] {len(failures)} source(s) failed to compile")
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
            if key != module and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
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
    # A name can be both an undefined import and a trapped export slot (the
    # RTTI objects MEikButtonGroup/CEikControlGroup in EIKCOCTL do).  The trap
    # is the authoritative body for the export directory; never emit a second
    # zero-returning stub for the same symbol.
    trap_names = {n for _, n, _ in traps}
    stubs = [s for s in stubs if s not in trap_names]
    print(f"[{module}] undefined after trap/stub dedupe: stubs={len(stubs)}")
    if traps:
        body = ["/* Generated by genuine/eikctl/build_eikctl.py: unimplemented\n"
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
    thunk_body = ["/* Generated by genuine/eikctl/build_eikctl.py: PE2 import "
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
    for key, ords in blocks:
        print(f"[{module}] import block {key}: {len(ords)} slot(s)")
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[{module}] {len(blocks)} provider blocks exceed "
                         f"KE32MaxImportDlls={K_MAX_IMPORT_DLLS}")

    script = HERE / "link_dll_eikctl.ld"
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

    modules = args.module or ["eikctl", "eikcoctl"]
    # INC_GEN is generated and owned by this chunk; rebuild it from scratch so
    # a symlink chosen on a previous (different header set) run cannot linger.
    if INC_GEN.exists():
        shutil.rmtree(INC_GEN)
    INC_GEN.mkdir(parents=True, exist_ok=True)
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    (IMPORTS / "inc").mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    srcfiles = []
    for m in modules:
        info = MODULES[m]
        for s in parse_mmp_sources(info["mmp"]):
            p = info["srcdir"] / s
            if p.exists():
                srcfiles.append(p)
    build_include_tree(srcfiles)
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
