#!/usr/bin/env python3
"""build_eikalert.py -- build the GENUINE EIKALERT.DLL (and EIKSVUI.DLL) as PE2 E32.

Sources are the unmodified upstream files named by the real MMPs in
upstream-symbian/oss.FCL.sf.mw.classicui/uifw/EikStd (read-only, never written):

  alertsrc/Eikalert.mmp  -> EIKALERT.DLL  UID 0x1000008D/0x100056DF
                            1 source (EIKALMCT.CPP), exports from
                            EABI/EikalertU.DEF (8 entries, positional)
  srvuisrc/EIKSRVUI.MMP  -> EIKSVUI.DLL   UID 0x1000008D/0x100053D0
                            8 sources (target eiksrvui.dll), exports from
                            EABI/EIKSVUIU.DEF (64 entries, positional)

This is the EIKON alarm control / EIKON server UI layer.  Conventions are the
proven genuine-source pipeline: tools/genuine_build.py flags/defines, a
generated casefold include tree, positional genuine EABI export tables
(-fno-rtti typeinfo/vtable slots trapped), PE2 packing with one import block
per resident provider via genuine/pack_multi.py, and e32read.py validation.
Libraries the MMPs link whose genuine image is NOT resident in
genuine/build/ become zero-returning port stubs whose source and manifest
live ONLY under genuine/eikalert/imports/ and obj/ -- never in any other
component's tree.  EUSER imports are real PE2 import slots bound from the
genuine bx86gcc euseru.def ordinals.

Usage (from qemu-port/):
  python3 genuine/eikalert/build_eikalert.py
  python3 genuine/eikalert/build_eikalert.py --module=eikalert
  python3 genuine/eikalert/build_eikalert.py --module=eiksrvui --compile-only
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

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/eikalert
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
UPUI = UP / "uifw"
EIKSTD = UPUI / "EikStd"
UIKON = UP / "commonuisupport" / "uikon"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
APPSUP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
WSERV = GRAPH / "windowing" / "windowserver"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
OSSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
AARCH = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport" / "appfw" / \
    "apparchitecture"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)
from elf2e32 import K_MAX_IMPORT_SLOTS, K_MAX_IMPORT_DLLS  # noqa: E402

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

PLAT = UP / "classicui_plat"
NOTIFIER_PLAT_INCS = [PLAT / "extended_notifiers_api" / "inc",
                      PLAT / "notifiers_api" / "inc",
                      # EIKALMCT.CPP includes "Eikalmct.h", which in this tree
                      # lives in the alarm_api platform header directory.
                      PLAT / "alarm_api" / "inc"]

# --- casefold include tree / helpers -----------------------------------------
# Headers where the port-glue substitute (uikon/imports/inc) would otherwise
# win the casefold race but the genuine upstream header is required.  Pinned
# through this chunk's imports/inc (first -I), same recipe as
# genuine/eikdlg/build_eikdlg.py.
PINS = {
    # babitflags.h: the sources need TBitFlags16/TBitFlags32 from the genuine
    # ossrv Babitflags.h; the uikon one-class stub lacks them.
    "babitflags.h": OSSRV / "lowlevellibsandfws" / "apputils" / "inc" /
        "Babitflags.h",
    # frmtlay.h: the genuine etext FRMTLAY.H defines TCursorSelection /
    # CTextLayout that EIKEDWIN.H/EIKSECED.H require and the uikon stub lacks;
    # pin the whole genuine etext family the FRMTLAY/TXTFRMAT chain pulls in
    # (same pins as genuine/eikdlg/build_eikdlg.py).
    "frmtlay.h": TXTLOC / "textrendering" / "textformatting" / "inc" /
        "FRMTLAY.H",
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
    "txtstyle_internal.h": TXTLOC / "textrendering" / "texthandling" / "inc" /
        "TXTSTYLE_INTERNAL.H",
    # s32strm.h: the genuine store header (ESTOR is resident, so the genuine
    # shape is preferable to the uikon stub).
    "s32strm.h": PDATA / "persistentstorage" / "store" / "INC" / "S32STRM.H",
    "s32strm.inl": PDATA / "persistentstorage" / "store" / "INC" /
        "S32STRM.INL",
    "s32std.h": PDATA / "persistentstorage" / "store" / "INC" / "S32STD.H",
    "s32std.inl": PDATA / "persistentstorage" / "store" / "INC" /
        "S32STD.INL",
    "s32file.h": PDATA / "persistentstorage" / "store" / "INC" / "S32FILE.H",
    "s32file.inl": PDATA / "persistentstorage" / "store" / "INC" /
        "S32FILE.INL",
    "s32filebufsize.h": PDATA / "persistentstorage" / "store" / "INC" /
        "S32FILEBUFSIZE.H",
    "s32stor.h": PDATA / "persistentstorage" / "store" / "INC" / "S32STOR.H",
    "s32stor.inl": PDATA / "persistentstorage" / "store" / "INC" /
        "S32STOR.INL",
    "s32share.h": PDATA / "persistentstorage" / "store" / "INC" /
        "S32SHARE.H",
    "s32share.inl": PDATA / "persistentstorage" / "store" / "INC" /
        "S32SHARE.INL",
    "s32buf.h": PDATA / "persistentstorage" / "store" / "INC" / "S32BUF.H",
    "s32buf.inl": PDATA / "persistentstorage" / "store" / "INC" /
        "S32BUF.INL",
    "s32page.h": PDATA / "persistentstorage" / "store" / "INC" / "S32PAGE.H",
    "s32page.inl": PDATA / "persistentstorage" / "store" / "INC" /
        "S32PAGE.INL",
    "s32mem.h": PDATA / "persistentstorage" / "store" / "INC" / "S32MEM.H",
    "s32mem.inl": PDATA / "persistentstorage" / "store" / "INC" /
        "S32MEM.INL",
    "barsread.h": OSSRV / "lowlevellibsandfws" / "apputils" / "inc" /
        "BARSREAD.H",
    # genuine APPARC umbrella + partner interface (the uikon stubs predate
    # the MApaEmbeddedDocObserver::TExitMode enum eikrted.h needs)
    "apparc.h": APPSUP / "appfw" / "apparchitecture" / "inc" / "APPARC.H",
    "apaidpartner.h": APPSUP / "appfw" / "apparchitecture" / "inc" /
        "apaidpartner.h",
    # RApaAppServiceBase/CApaAppServiceBase/CApaAppServer: genuine
    # ApaServerApp.h is the real definition; the glue apasvst.h duplicates
    # it and would double-define.
    "apasvst.h": APPSUP / "appfw" / "apparchitecture" / "inc" /
        "ApaServerApp.h",
    # genuine EikServerApp.h includes <apaserverapp.h> for
    # CApaAppServer/CApaAppServiceBase/TCustomResult (same genuine source)
    "apaserverapp.h": APPSUP / "appfw" / "apparchitecture" / "inc" /
        "ApaServerApp.h",
    "akncapserverclient.h": UP / "classicui_plat" / "avkon_ui_server_api" /
        "inc" / "akncapserverclient.h",
    # genuine APPARC client API: the uikon apgcli.h stub lacks the 2-arg
    # StartApp(CApaCommandLine&, TThreadId&) overload and
    # CApaWindowGroupName::NewL(RWsSession&, const TDesC&) that
    # EIKSRVUI.CPP calls.
    "apgcli.h": APPSUP / "appfw" / "apparchitecture" / "inc" / "APGCLI.H",
    # genuine BAUTILS.H (TResourceReader/RResourceReader overloads); the
    # uikon glue bautils.h predates them
    "bautils.h": OSSRV / "lowlevellibsandfws" / "apputils" / "inc" /
        "BAUTILS.H",
    # CApaWindowGroupName's full NewL set: the uikon apgwgnam stub predates
    # the NewL(RWsSession&, const TDesC&) call EIKSRVUI.CPP makes.  (apaid.h
    # deliberately NOT pinned: the genuine APAID.H redefines TApaAppCapability
    # against the glue apadef.h; the glue apgcli.h/TApaAppInfo shape is kept.)
    # TApaAppInfo/TApaAppCapability complete pair: pin BOTH apaid.h and
    # apadef.h to the genuine headers (mixing genuine APAID.H with the glue
    # APADEF.H double-defines TApaAppCapability; genuine APADEF.H carries
    # TApaAppCaption).
    "apaid.h": APPSUP / "appfw" / "apparchitecture" / "inc" / "APAID.H",
    "apadef.h": APPSUP / "appfw" / "apparchitecture" / "inc" / "APADEF.H",
    "apgwgnam.h": APPSUP / "appfw" / "apparchitecture" / "inc" /
        "APGWGNAM.H",
    # genuine VIEWCLI.H: CVwsSessionWrapper's SetClientRequestTimeOut/
    # EnableServerBlankScreen/ShutdownViewServer; the uikon viewcli stub
    # predates them.
    "viewcli.h": APPSUP / "appfw" / "viewserver" / "inc" / "VIEWCLI.H",
    # TAlarmId/TAlarmStatus/TAlarmCategory (the uikon asshddefs shim is
    # empty; EIKALSrv/ASCliSession need the genuine alarm-server types)
    "asshddefs.h": APPSUP / "commonappservices" / "alarmserver" /
        "Shared" / "Include" / "ASShdDefs.h",
    # MVwsSessionWrapperObserver: genuine viewclipartner.h — the glue copy
    # redefines the class against genuine VIEWCLI.H
    "viewclipartner.h": APPSUP / "appfw" / "viewserver" / "inc" /
        "viewclipartner.h",
    # class MVwsAppStarter (CEikServAppStarter derives from it): the uikon
    # vwsappst stub forward-declares only
    "vwsappst.h": APPSUP / "appfw" / "viewserver" / "inc" / "VWSAPPST.H",
}
# Reconstructs the epoc32/include layout the genuine sources assume
# (<uikon/eiksvfty.h>, <uikon/eiknotifyalert.h>, <coemain.h>, ... and
# case-insensitive spellings).  Same directory set as the proven
# genuine/eikdlg recipe; other chunks' imports/inc glue is consumed READ-ONLY.
CONE = UP / "lafagnosticuifoundation" / "cone"
UILAF = UP / "commonuisupport" / "uilaf"
GUL = UP / "lafagnosticuifoundation" / "uigraphicsutils"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
UIRES = REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources"
AVKON = UPUI / "AvKon"
SCREENDRIVER = GRAPH / "graphicsdeviceinterface" / "screendriver"
APPUTILS = OSSRV / "lowlevellibsandfws" / "apputils" / "inc"
APMIME = OSSRV / "genericservices" / "mimerecognitionfw" / "inc"
ECOM_INC = OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc"
UIKON_IMPORTS_INC = PORT / "genuine" / "uikon" / "imports" / "inc"
AVKON_IMPORTS_INC = PORT / "genuine" / "avkon" / "imports" / "inc"

CASEFOLD_DIRS = {
    "": [IMPORTS / "inc", UIKON_IMPORTS_INC, AVKON_IMPORTS_INC,
         EIKSTD / "alertsrc", EIKSTD / "alertinc", EIKSTD / "inc",
         EIKSTD / "dlginc", EIKSTD / "cdlginc", EIKSTD / "coctlinc",
         EIKSTD / "srvuiinc", EIKSTD / "srvuisrc", EIKSTD / "EABI",
         UPUI / "inc", UP / "inc",
         AVKON / "inc", AVKON / "animdllinc", AVKON / "notifinc",
         AVKON / "srcdata", AVKON / "CenRep",
         UIKON / "coreinc", UIKON / "srvinc", UIKON / "coresrc",
         UIKON / "srvsrc",
         CONE / "inc", CONE / "src",
         UILAF / "inc", UILAF / "resource", UPUI / "uiklaf" / "inc",
         GUL / "gulinc", GUL / "tulinc",
         UP / "lafagnosticuifoundation" / "bmpanimation" / "inc",
         UP / "lafagnosticuifoundation" / "graphicseffects",
         WSERV / "inc", WSERV / "inc" / "Graphics",
         GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
         GRAPH / "graphicsresourceservices" /
             "graphicsresourceinterface" / "inc",
         EKA / "include", EKA / "euser", EKA / "euser" / "epoc",
         PLAT / "alarm_api" / "inc",
         # every classicui_plat *_api/inc header dir (buttons_api/eikbtgpc.h,
         # alarm_api/eikalmct.h, notifier api, ...) -- the MMPs' "notifier
         # removal workaround" includes plus the header spread the sources use
         *sorted(PLAT.glob("*/*/inc")),
         *sorted(PLAT.glob("*/inc")),
         # uiresources_pub *_api/inc (AknFontCategory.hrh, ...)
         *sorted(UIRES.glob("uiresources_pub/*/inc")),
         *sorted(UIRES.glob("uiresources_plat/*/inc")),
         TXTLOC / "fontservices" / "fontstore" / "inc",
         PDATA / "persistentstorage" / "store" / "INC",
         PORT / "genuine" / "fonts" / "fntstr" / "inc",
         PORT / "genuine" / "gdi" / "inc",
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
         APPSUP / "commonappservices" / "alarmserver" / "Client" / "Include",
         APPSUP / "commonappservices" / "alarmserver" / "Shared" / "Include",
         APPUTILS, APMIME, ECOM_INC,
         PORT / "build" / "export", PORT / "inc", IMPORTS / "inc"],
    "uikon": [UIKON / "coreinc", UIKON / "coresrc", UIKON / "srvinc",
              UIKON / "srvsrc",
              # uikon/eiksrvui.h lives in the application_switching_api plat
              # header tree in this FCL snapshot, under its own uikon/ subdir.
              UP / "classicui_plat" / "application_switching_api" / "inc" /
              "uikon"],
    "uiklaf/public": [UILAF / "inc"],
    "uiklaf/private": [UILAF / "inc"],
    "uiklafgt": [UILAF / "resource"],
    "graphics": [GDI / "inc", BITGDI / "inc", FBS / "inc",
                 SCREENDRIVER / "inc", WSERV / "inc",
                 WSERV / "inc" / "Graphics",
                 GRAPH / "graphicsresourceservices" /
                     "graphicsresourceinterface" / "inc",
                 PORT / "genuine" / "gdi" / "inc", IMPORTS / "inc"],
    "graphics/gdi": [GDI / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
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
    "hb/hbcore": [IMPORTS / "inc" / "hb" / "hbcore"],
}

# The genuine sources spell quoted includes in their original mixed case
# ("Eikalmct.h") while the on-disk file is EIKALMCT.H: Linux g++ include
# lookup is case-sensitive, so the tree must carry the EXACT spelling every
# source uses.  Same recipe as genuine/eikctl/build_eikctl.py.
INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[>"]')

MODULES = {
    # uifw/EikStd/alertsrc/Eikalert.mmp
    "eikalert": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x100056DF,
        "def": EIKSTD / "EABI" / "EikalertU.DEF",
        "srcsets": [(EIKSTD / "alertsrc", ["EIKALMCT.CPP"])],
        "incs": [EIKSTD / "alertsrc", EIKSTD / "alertinc", EIKSTD / "inc",
                 UPUI / "inc", UP / "inc"] + NOTIFIER_PLAT_INCS,
    },
    # uifw/EikStd/srvuisrc/EIKSRVUI.MMP (target eiksrvui.dll, DEFFILE
    # EIKSVUI.DEF -> EABI/EIKSVUIU.DEF): the genuine EIKSVUI image.
    "eiksrvui": {
        "kind": "dll",
        "prefix": "eikalert_prefix.h",
        "uid2": 0x1000008D, "uid3": 0x100053D0,
        "def": EIKSTD / "EABI" / "EIKSVUIU.DEF",
        "source_override": {"EIKSRVUI.CPP": HERE / "patched" / "EIKSRVUI.CPP"},
        "srcsets": [(EIKSTD / "srvuisrc",
                     ["EIKNFYUI.CPP", "EIKSRVUI.CPP",
                      "AknNotifierControllerPlugin.cpp", "eikkeysoundmap.cpp",
                      "EikLafShutStarter.cpp", "EikLafShutScheduler.cpp",
                      "AknEikAudioToneObserver.cpp", "eikkeysoundserver.cpp"])],
        "defines": ["SYMBIAN_ENABLE_SPLIT_HEADERS"],
        "incs": [EIKSTD / "srvuisrc", EIKSTD / "inc", UPUI / "AvKon" / "inc",
                 UPUI / "AvKon" / "animdllinc", UPUI / "inc", UP / "inc",
                 EIKSTD / "srvuiinc", EIKSTD / "dlginc", EIKSTD / "cdlginc"]
                + NOTIFIER_PLAT_INCS,
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  A provider's import block is bound
# from its genuine EABI .def ordinal order; an import resolves to a provider
# only when the provider's genuine image is resident in genuine/build/ --
# otherwise the symbols fall through to port stubs (imports/).
PROVIDER_DEFS = [
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("bafl", OSSRV / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("apparc", AARCH / "apparc" / "eabi" / "APPARCU.DEF"),
    ("apgrfx", AARCH / "apparc" / "eabi" / "apgrfx_legacyu.def"),
    ("apserv", AARCH / "apparc" / "eabi" / "apserv_legacyu.def"),
    ("apfile", AARCH / "apparc" / "eabi" / "apfile_legacyu.def"),
    ("cone", UP / "lafagnosticuifoundation" / "cone" / "eabi" / "CONEU.DEF"),
    ("eikcore", UIKON / "eabi" / "EIKCOREU.DEF"),
    ("eiksrv", UIKON / "eabi" / "EIKSRVU.DEF"),
    ("eiksrvc", UIKON / "eabi" / "EIKSRVCU.DEF"),
    ("eikctl", UPUI / "eikctl" / "EABI" / "EIKCTLU.DEF"),
    ("eikcoctl", EIKSTD / "EABI" / "EIKCOCTLU.DEF"),
    ("eikdlg", EIKSTD / "EABI" / "EIKDLGU.DEF"),
    ("eikcdlg", EIKSTD / "EABI" / "EIKCDLGU.DEF"),
    ("avkon", UPUI / "AvKon" / "EABI" / "AVKONU.def"),
    ("aknnotify", UPUI / "AvKon" / "EABI" / "AknNotifyU.DEF"),
    # The genuine CDL engine (genuine/build/CDLENGINE.DLL, from
    # genuine/akngraphics/cdl/build_cdlengine.py): the provider whose
    # CdlEngineU.DEF ordinals the loader binds for CdlEngine calls.  Before
    # this provider EIKSRVUI's CdlEngine::GetFunction import was a
    # zero-returning link stub, so CEikServAppUi::LoadBitmapCursorsL's
    # AknLayoutScalable_Avkon::cursor_primary_pane() (GetFunction
    # uid=0x1020384e api=0x7ce then `call *%eax`) jumped to NULL and the
    # #PF at eip=0 killed EikAppUiServerThread -- the same binding avkon,
    # uikon, eikctl, aknskins and fontprovider already carry.
    ("cdlengine", UIRES / "layouts" / "cdl" / "CdlEngine" / "EABI" /
     "CdlEngineU.DEF"),
    ("estor", PDATA / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("centralrepository", PDATA / "persistentstorage" / "centralrepository" /
     "eabi" / "CENTRALREPOSITORYU.DEF"),
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" /
     "EComu.def"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
]

# EIKALERT's own def, so EIKSRVUI can bind eikalert imports to it once the
# image built by this script is resident.
EIKALERT_DEF = EIKSTD / "EABI" / "EikalertU.DEF"

# Export slots the .def lists that this toolchain does not emit: with
# -fno-rtti the typeinfo objects have no source; vtables/thunks of classes
# whose layout differs under gcc are trapped too (same policy as
# genuine/bafl and genuine/eikdlg).  Trapping keeps every later ordinal
# positionally correct; calling one panics with its .def ordinal.
TRAP_PREFIXES = (
    "_ZTI", "_ZTS",               # typeinfo objects
    "_ZTV",                       # vtables
    "_ZTh", "_ZTv",               # virtual / non-virtual thunk tables
)


def trappable(symbol):
    return symbol.startswith(TRAP_PREFIXES)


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
    """[(key, {mangled name: 1-based ordinal})] for every importable provider."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        tables.append((key, {name: ordinal
                             for ordinal, name in gb.parse_def(deff)}))
    if EIKALERT_DEF.exists():
        tables.append(("eikalert",
                       {name: ordinal
                        for ordinal, name in gb.parse_def(EIKALERT_DEF)}))
    return tables


# --- shell helpers -----------------------------------------------------------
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
    (IMPORTS / "inc").mkdir(parents=True, exist_ok=True)
    # drop stale pins from earlier builds (a no-longer-pinned header must not
    # keep shadowing the casefold winner)
    for stale in list(IMPORTS.glob("inc/*")):
        if stale.is_symlink():
            name = stale.name.lower()
            if name not in {n.lower() for n in PINS}:
                stale.unlink()
    for name, target in PINS.items():
        if not target.exists():
            raise SystemExit(f"pin target missing: {name} -> {target}")
        for alias in (name, name.lower(), name.upper(),
                      Path(name).stem.lower() + Path(name).suffix):
            link = IMPORTS / "inc" / alias
            if not link.exists() and not link.is_symlink():
                link.symlink_to(target.resolve())
    """Recreate the epoc32/include layout as a lowercase+exact-case symlink
    tree: alias variants for every file, then a scan of all tree headers plus
    the component's genuine sources for every #include spelling actually used."""
    all_sources = []
    for mod in MODULES.values():
        for base, names in mod["srcsets"]:
            all_sources += [base / n for n in names]
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if not srcdir.is_dir():
                continue
            for f in srcdir.iterdir():
                if f.is_file():
                    files.append(f)
        for f in files:
            for alias in (f.name, f.name.lower(), f.stem + f.suffix.lower(),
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
            for m in INCLUDE_RE.finditer(text):
                inc_name = m.group(1)
                if "/" in inc_name or (d / inc_name).exists():
                    continue
                link = byfold.get(inc_name.lower())
                if link is not None:
                    alias = d / inc_name
                    if not alias.exists() and not alias.is_symlink():
                        alias.symlink_to(link.resolve())
    # AVKON's build generated the compile-time resource headers (.rsg) and
    # bitmap-id enums (.mbg) from the genuine .rss/.bmp sources; reuse those
    # generated bytes read-only, mirrored into this chunk's tree (same recipe
    # as genuine/eikctl/build_eikctl.py).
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
    shoff = struct.unpack_from("<I", blob, 32)[0]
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


ENTRY_STUB = """
/* Generated by build_eikalert.py: image entry stub.  A DLL's real work is
   done on demand from its exported functions. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_STUB = """/* Generated by build_eikalert.py: PE2 import thunks (one per import slot). */
.section .text
"""


def stub_body(module, symbols):
    """Zero-returning port stubs for `symbols` (generated, imports/ only)."""
    body = [
        f"/* Generated by build_eikalert.py: zero-returning port stubs for "
        f"{module}: symbols the genuine sources call but whose genuine "
        f"provider image is not resident in genuine/build/.  Manifest: "
        f"obj/{module}_stubs.json. */\n.section .text\n",
    ]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    f"    xor %eax, %eax\n    ret\n.size {sym}, .-{sym}\n")
    body.append(".globl E32MissingExportTrap\n"
                ".type E32MissingExportTrap, @function\n"
                "E32MissingExportTrap:\n"
                "    int3\n"
                "9:  jmp 9b\n"
                ".size E32MissingExportTrap, .-E32MissingExportTrap\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def module_sources(mod):
    sources = []
    # Port-owned source overrides (same mechanism as genuine/uikon's
    # source_override): a genuine source copied into HERE/patched/ replaces its
    # read-only upstream counterpart.  Used for observation markers only
    # ([SRVUITRACE] in EIKSRVUI.CPP).
    overrides = mod.get("source_override", {})
    for base, names in mod["srcsets"]:
        for n in names:
            if n in overrides:
                if not overrides[n].exists():
                    raise SystemExit(f"source_override missing: "
                                     f"{n} -> {overrides[n]}")
                sources.append(overrides[n])
            else:
                sources.append(base / n)
    sources += sorted(IMPORTS.glob("*.cpp"))
    return sources


RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"


def generate_eiksrvui_rsg():
    """Run the genuine host rcomp over EIKSRVUI.RSS (EIKSRVUI.MMP's START
    RESOURCE block) and link the generated eiksrvui.rsg into the casefold
    tree.  Generated bytes land ONLY in this chunk's obj/."""
    if (INC_GEN / "eiksrvui.rsg").exists():
        return
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    rss = EIKSTD / "srvuisrc" / "EIKSRVUI.RSS"
    pp = OBJ / "eiksrvui_pp.rss"
    rsc = OBJ / "eiksrvui.rsc"
    rsg = OBJ / "eiksrvui.rsg"
    # avkon.rh's STRUCT defaults reference R_AVKON_* labels, and the .rss
    # includes <avkon.rh> BEFORE <avkon.rsg> -- cpp would leave those labels
    # unexpanded inside the STRUCT definitions.  The pre-pass wrapper pulls
    # avkon.rsg/avkon.mbg in FIRST so every label cpp expands.  The stub
    # avkon.mbg (avkon/imports/inc) lacks the qgn_indi_cursor_* bitmap ids
    # EIKSRVUI.RSS uses; define those as 0 (port glue, obj/ manifest only).
    wrapper = OBJ / "eiksrvui_ppwrap.rss"
    wrapper.write_text('#include <avkon.rsg>\n#include <avkon.mbg>\n'
                       '#include <EIKSRVUI.RSS>\n')
    incs = [f"-I{p}" for p in (INC_GEN, IMPORTS / "inc", UIKON_IMPORTS_INC,
                               AVKON_IMPORTS_INC,
                               UP / "classicui_plat" /
                               "avkon_localised_texts_api" / "loc",
                               EIKSTD / "srvuisrc")
            if Path(p).is_dir()]
    # rcomp has no preprocessor of its own: the reference build runs cpp over
    # the .rss first.  -P drops the #line markers.
    r = run("gcc", "-E", "-x", "c", "-P", *incs,
            f"-DEMbmAvkonQgn_indi_cursor_lr=0",
            f"-DEMbmAvkonQgn_indi_cursor_rl=0",
            str(wrapper), "-o", str(pp))
    if r.returncode:
        raise SystemExit(f"[eiksrvui] cpp pre-pass failed for {rss}")
    r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
    if r.returncode:
        raise SystemExit(f"[eiksrvui] rcomp failed for {rss}")
    for alias in ("eiksrvui.rsg", "EIKSRVUI.rsg", "EIKSRVUI.RSG"):
        link = INC_GEN / alias
        if not link.exists() and not link.is_symlink():
            link.symlink_to(rsg.resolve())
    print(f"[eiksrvui] rcomp EIKSRVUI.RSS -> eiksrvui.rsg "
          f"({rsg.stat().st_size} bytes)")


def build_module(name, mod, euser, compile_only=False):
    incs = [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
           [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    # -Wno-narrowing: genuine headers initialise TInt32 from >0x7fffffff
    # literals (vwsdef.h).  -fpermissive: genuine EIKEDWIN.H line 1564 has an
    # extra member qualification gcc rejects outright (same concession as
    # genuine/eikctl and genuine/eikdlg).
    flags = list(gb.COMPILE_FLAGS) + ["-Wno-narrowing", "-fpermissive"]
    if mod.get("prefix"):
        # port-glue prefix header (-include): the genuine sources assume a
        # finished epoc32/include; see imports/eikalert_prefix.h
        flags += ["-include", str(IMPORTS / mod["prefix"])]
    sources = module_sources(mod)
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
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in euser:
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
    return link_and_pack(name, mod, objs, imports, unknown, incs, defines,
                         flags)


def link_and_pack(name, mod, objs, imports, stubs, incs, defines, flags):
    # -- exports ---------------------------------------------------------------
    exports = gb.parse_def(mod["def"])
    defined = defined_symbols(objs)
    traps, fatal = [], []
    for ordinal, exp in exports:
        if exp in defined:
            continue
        (traps if trappable(exp) else fatal).append((ordinal, exp))
    if fatal:
        raise SystemExit(f"[{name}] exports with no source and no trap policy: "
                         f"{fatal[:6]}")
    extra_objs = []
    if traps:
        body = ["/* Generated by build_eikalert.py: unimplemented genuine "
                "export slots (trapped per TRAP_PREFIXES policy). */\n"
                ".section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        print(f"[{name}] {len(traps)} export slots trapped (no source in tree)")
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name,
         "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
        indent=1) + "\n")

    if exports:
        pad = OBJ / f"{name}_export_pad.s"
        pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                       ".global _genuine_export_base\n_genuine_export_base:\n"
                       f".space {4 * len(exports)}\n")
        pad_obj = OBJ / f"{name}_export_pad.o"
        compile_one(pad, pad_obj, incs, defines, flags)
        extra_objs.append(pad_obj)

    if stubs:
        stubs_file = IMPORTS / f"{name}_stubs.S"
        stubs_file.write_text(stub_body(name, sorted(stubs)))
        extra_objs.append(write_asm(stubs_file, stubs_file.read_text()))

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

    script = HERE / "link_dll_eikalert.ld"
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
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        # trapped slots are also defined (by the trap stub), so this handles
        # both real and trapped exports uniformly
        if exp not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF "
                             f"symbol missing from final link")
        target = symbols[exp][0] - CODE_BASE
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
                    help="compile sources and report stub symbols only")
    args = ap.parse_args()

    modules = args.module or ["eikalert"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    if not args.module or "eiksrvui" in args.module:
        generate_eiksrvui_rsg()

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
