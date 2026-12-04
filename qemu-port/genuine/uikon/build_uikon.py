#!/usr/bin/env python3
"""build_uikon.py -- build the GENUINE UIKON images (cone, eikcore, eiksrv,
eiksrvc, eiksrvs) as PE2 E32.

Sources are the unmodified upstream files named by the real MMP/INF files in
upstream-symbian/oss.FCL.sf.mw.classicui (read-only, never written):

  lafagnosticuifoundation/cone/group/CONE.MMP          -> ../src    -> cone.dll
  commonuisupport/uikon/group/EIKCORE.MMP              -> ../coresrc -> eikcore.dll
  commonuisupport/uikon/group/eiksrv.mmp               -> ../srvsrc  -> eiksrv.dll
  commonuisupport/uikon/group/EIKSRVC.MMP              -> ../srvsrc  -> eiksrvc.dll
  commonuisupport/uikon/group/EIKSRVS.MMP              -> ../srvsrc  -> eiksrvs.exe
      (TARGETTYPE exe, UID 0x1000008D 0x10003A4A, epocstacksize 0x5000, one
       source EIKSRVS.CPP; libraries euser/cone/eikcore/eiksrv -- the EXE
       packing follows the genuine/aknskinsrv AknSkinSrvMain recipe: port
       startup user/start.S + user/runtime.c, glue eiksrvs_glue.cpp calling
       the genuine E32Main, uid1 KExecutableImageUidValue, no export
       directory, MMP stack stamped)

Exports come from the genuine {eabi} defs named by the audit
(GUI_BUILD_PATH_AUDIT.md) -- commonuisupport/uikon/eabi/{CONEU,EIKCOREU,
EIKSRVU,EIKSRVCU}.DEF -- which are already Itanium-mangled GCC names, i.e.
exactly the mangling this toolchain emits, so the map is the identity unless a
module supplies an explicit export_map.

Conventions (compile flags, define set, include roots, link scripts, parse_def,
CODE_BASE) are imported from tools/genuine_build.py, the proven genuine-source
pipeline; PE2 packing with N provider blocks is genuine/pack_multi.py.  The
piece neither provides -- a DLL with BOTH many PE2 imports and a genuine export
directory -- is the same two-pass link build_gdi.py uses.

What the tree does not contain: the remaining EIKON/CONE library *bodies* (clock,
fepbase, uiklaf, egul, viewcli, media, c32, alarm, vws*) and their SDK headers.
The libraries the rest of the port does build -- bafl, apparc, apgrfx, ws32,
efsrv, etext, estor, centralrepository, ecom and the HAL user library -- are
PROVIDER_DEFS entries, so their symbols bind to the resident genuine DLLs
instead.  Declarations-only headers for the absent libraries live in
genuine/uikon/imports/inc; every symbol they declare that no genuine object in
the image defines gets an explicit link stub, recorded per module in
obj/<m>_stubs.json so tools/r1_genuine_uikon_test.py can report exactly how much
of each image is genuine code and how much is port stub.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/uikon
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
GRAPH = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (compile flags/defines/link scripts)
import pack_multi                     # noqa: E402  (PE2 packer, N provider blocks)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KExecutableImageUidValue, KImageDll,
)

INC_GEN = HERE / "inc"                  # generated casefold include tree

# Names this chunk owns outright: the graphics chunk carries smaller substitutes
# for the same SDK headers, and these are the UIKON supersets (signature checks,
# descriptor-array readers, extra file utilities).  They are not symlinked into
# the include tree, so <barsc.h> resolves to genuine/uikon/imports/inc.
# The s32* names are genuine-header pins (the build_eikdlg.py pattern): the
# casefold tree resolves them to the pre-genuine SUBSTITUTE headers in
# genuine/gdi/imports/inc, which lack the MExternalizer/TStreamRef templates
# the genuine text-and-loc headers need.  Pinning them to the genuine store
# headers and keeping them out of the casefold tree makes <s32std.h> resolve
# to the pinned files below.
OVERRIDE_NAMES = {"barsc.h", "barsread.h", "bautils.h", "estor.h",
                  "s32std.h", "s32std.inl", "s32strm.h", "s32strm.inl",
                  "s32stor.h", "s32stor.inl", "s32buf.h", "s32buf.inl",
                  "s32share.h", "s32share.inl", "s32page.h", "s32page.inl",
                  "s32mem.h", "s32mem.inl", "s32file.h", "s32file.inl",
                  "s32filebufsize.h"}

OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

CONE = UP / "lafagnosticuifoundation" / "cone"
UIKON = UP / "commonuisupport" / "uikon"
EIKSTD = UP / "uifw" / "EikStd"
# uiklaf's LafNew.CPP is the genuine implementation of the LafEnv extension
# hooks (HandleExtensionEventL / DisplayAlertAsNotifier / PolicyItem).  Its
# HandleExtensionEventL is what calls CAknEnv::InstallAknEnvAsExtensionL and
# CAknEnv::ConstructL -- the only path to CdlEngine::CreateCdlEngineL.  Compiling
# it replaces the zero-return link stub that swallowed the whole CDL init.
UIKLAF_SRC = UP / "uifw" / "uiklaf" / "src"
AVKON = UP / "uifw" / "AvKon"
UILAF = UP / "commonuisupport" / "uilaf"
GUL = UP / "lafagnosticuifoundation" / "uigraphicsutils"
WSERV = GRAPH / "windowing" / "windowserver"
GDI = GRAPH / "graphicsdeviceinterface" / "gdi"
BITGDI = GRAPH / "graphicsdeviceinterface" / "bitgdi"
FBS = GRAPH / "fbs" / "fontandbitmapserver"
SCREENDRIVER = GRAPH / "graphicsdeviceinterface" / "screendriver"
SG = GRAPH / "graphicsresourceservices"

# Upstream clones carrying the PROVIDER defs CONE/EIKCORE import against: the
# resident genuine images this tree already builds (BAFL, APPARC/APGRFX, ETEXT,
# ESTOR, CENTRALREPOSITORY) live outside the two classicui/graphics clones.
OSS = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
TXTLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
APPSUP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.appsupport"
AARCH = APPSUP / "appfw" / "apparchitecture"

# Genuine-header pins (build_eikdlg.py pattern): symlinks created in
# imports/inc when missing.  The genuine store headers are strictly more
# genuine than the gdi substitutes they displace (ESTOR.DLL is a resident
# genuine image), exactly as build_eikdlg.py already pins them for the
# dialog layers.
HEADER_PINS = {
    "s32std.h": PDATA / "persistentstorage" / "store" / "INC" / "S32STD.H",
    "s32std.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32STD.INL",
    "s32strm.h": PDATA / "persistentstorage" / "store" / "INC" / "S32STRM.H",
    "s32strm.inl": PDATA / "persistentstorage" / "store" / "INC" / "S32STRM.INL",
    # s32stor.h carries CPersistentStore/CStreamStore (genuine APPARC.H's
    # WriteRootStreamL signatures need it; the gdi substitute predates it).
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

# --- casefold include tree -------------------------------------------------
# Symbian include spelling is case-insensitive on the reference platforms; the
# upstream tree keeps per-component inc/ dirs with uppercase names.  Rebuild the
# epoc32/include layout as a symlink tree (generated, git-ignored) so that both
# <coecntrl.h> and "COECNTRL.H" resolve, and <graphics/...> keeps working.
CASEFOLD_DIRS = {
    "": [
        CONE / "inc", CONE / "src",
        UIKON / "coreinc", UIKON / "srvinc", UIKON / "coresrc", UIKON / "srvsrc",
        UILAF / "inc", UILAF / "resource",
        GUL / "gulinc", GUL / "tulinc",
        WSERV / "inc", WSERV / "inc" / "Graphics",
        GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
        SG / "graphicsresourceinterface" / "inc",
        # Genuine text-and-loc headers: imports/inc/{txtfrmat,txtfmlyr,
        # txtrich,frmtlay,mparser}.h are symlinks to these trees now (the
        # pre-genuine-ETEXT shims declared CParaFormat with a WRONG layout --
        # iLineSpacingInTwips at +4, clobbering the genuine iTabList at +4,
        # the EikAppUiServerThread #PF of PHASE-9).  The dirs also resolve
        # the transitive includes of the genuine headers (txtfmstm,
        # txtetext, txtstyle, tagma, frmlaydt, ...).
        TXTLOC / "textrendering" / "texthandling" / "inc",
        TXTLOC / "textrendering" / "textformatting" / "inc",
        EKA / "include",
        KH / "halservices" / "hal" / "inc",
        KH / "userlibandfileserver" / "fileserver" / "inc",
        PORT / "genuine" / "gdi" / "imports" / "inc",
        IMPORTS / "inc",
    ],
    "graphics": [
        GDI / "inc", BITGDI / "inc", FBS / "inc", SCREENDRIVER / "inc",
        WSERV / "inc", WSERV / "inc" / "Graphics", WSERV / "inc" / "Graphics" / "openwfc",
        SG / "graphicsresourceinterface" / "inc", IMPORTS / "inc",
    ],
    "graphics/gdi": [GDI / "inc"],
    "uikon": [UIKON / "coreinc", UIKON / "coresrc", UIKON / "srvinc", UIKON / "srvsrc"],
    "uiklaf/private": [UILAF / "inc"],
    "uiklaf/public": [UILAF / "inc"],
    "uiklafgt": [UILAF / "resource"],
    "graphics/cone": [CONE / "inc"],
    "graphics/uigraphicsutils": [GUL / "gulinc"],
    "ecom": [IMPORTS / "inc"],
    "mda/client": [IMPORTS / "inc"],
    "graphics/bitgdi": [BITGDI / "inc"],
    "bitgdi": [BITGDI / "inc"],
    "sgresource": [SG / "graphicsresourceinterface" / "inc"],
    "graphics/sgresource": [SG / "graphicsresourceinterface" / "inc"],
}

# --- per-module build descriptions (from the MMPs) -------------------------
MODULES = {
    "cone": {
        "uid2": 0x1000008D, "uid3": 0x10003A41,
        "def": CONE / "eabi" / "CONEU.DEF",
        "srcpath": CONE / "src",
        "source_override": {"COEMAIN.CPP": HERE / "inc" / "COEMAIN.CPP",
                            "ecom_info_glue.cpp": HERE / "inc" / "ecom_info_glue.cpp"},
        "sources": ["COEAUI.CPP", "COECCNTX.CPP", "COECNTRL.CPP", "COEFEP.CPP",
                    "COEHELP.CPP", "COEMAIN.CPP", "coesndpy.cpp", "COEUTILS.CPP",
                    "Coemop.cpp", "COEMAINSECUREFEP.CPP", "COEFONT.cpp",
                    "COEFONTPROVIDER.cpp", "coetextdrawer.cpp",
                    "coecontrolarray.cpp", "CoeDataStorage.cpp", "CoeColorUse.cpp",
                    "ecom_info_glue.cpp",
                    "COECNTSS.CPP", "COEVIEW.CPP", "coevwman.cpp", "COEPRIV.CPP",
                    "COEINPUT.CPP", "CoeEnvExtra.cpp"],
        "incs": [CONE / "inc", CONE / "src"],
    },
    "eikcore": {
        "uid2": 0x1000008D, "uid3": 0x10004892,
        "def": UIKON / "eabi" / "EIKCOREU.DEF",
        "srcpath": UIKON / "coresrc",
        "source_override": {"EIKENV.CPP": HERE / "inc" / "EIKENV.CPP",
                            "EIKAPP.CPP": HERE / "inc" / "EIKAPP.CPP",
                            "EIKRUTIL.CPP": HERE / "inc" / "EIKRUTIL.CPP",
                            "ecom_info_glue.cpp": HERE / "inc" / "ecom_info_glue.cpp"},
        "sources": ["EIKENV.CPP", "EIKAPPUI.CPP", "eikamnt.cpp", "EIKAPP.CPP",
                    "eikbhelp.cpp", "EIKDEBUG.CPP", "EIKDOC.CPP", "EIKEMBAL.CPP",
                    "eikerror.cpp", "EikServerApp.cpp", "EIKFCTRY.CPP",
                    "EIKFUTIL.CPP", "eiklibry.cpp", "EIKMOBS.CPP", "EIKMSG.CPP",
                    "EIKPROC.CPP", "EIKRUTIL.CPP", "EIKSCNCL.CPP", "EIKSHUT.CPP",
                    "eikvcurs.cpp", "EIKSTART.CPP", "eikprivate.cpp",
                    "ecom_info_glue.cpp",
                    "eikenvextra.cpp", "EIKGULUTIL.CPP"],
        # Genuine EIKCOCTL bodies the EIKCOREU.DEF export slots reference:
        # CEikStatusPane / CEikStatusPaneBase (eikspane.cpp, 71 def slots,
        # ABSENT until now) and CEikButtonGroupContainer (EIKBTGPC.CPP).  The
        # copies under genuine/eikctl/inc/ are symlinks to exactly these
        # unmodified upstream files (named by EIKCOCTL.MMP), so the upstream
        # coctlsrc paths are used directly.
        # eikspane.cpp / EIKBTGPC.CPP: genuine EIKCOCTL bodies referenced by
        # EIKCOREU.DEF (status pane + button group container).
        # eikspmod.cpp defines TEikStatusPaneInit::LoadDefaults,
        # CEikStatusPaneSetInit::FindL and CEikStatusPaneLayout::AknLayoutRect,
        # which were previously zero-return link stubs (no frozen DEF exports
        # them, so they cannot be imported -- the genuine body must be linked).
        # LafNew.CPP supplies the real LafEnv::HandleExtensionEventL, which is
        # the only call site of CAknEnv::InstallAknEnvAsExtensionL /
        # CAknEnv::ConstructL and therefore the entry to genuine CDL init.
        # lafenv.cpp supplies the real LafEnv::CreateSystemFontsL /
        # LafEnv::MatchFont: without them CEikonEnv::InitSystemFontsL leaves
        # iNormalFont NULL (the zero-return link stubs) and the first CEikLabel
        # font operation faults (measured: CEikCba::ConstructFromResourceL
        # -> CEikLabel::MinimumSize -> iFont->HeightInPixels() #PF).  EIKSRVS
        # is not the first-started app thread, so the file's
        # AknFontProvider::InitializeSystemL branch (FONTPROVIDER.DLL, not
        # built here) is unreachable and may stay a zero-return stub.
        "extra": [EIKSTD / "coctlsrc" / "eikspane.cpp",
                  EIKSTD / "coctlsrc" / "EIKBTGPC.CPP",
                  EIKSTD / "coctlsrc" / "eikspmod.cpp",
                  UIKLAF_SRC / "LafNew.CPP",
                  UIKLAF_SRC / "lafenv.cpp"],
        # The EIKCOCTL bodies were written against the finished epoc32/include
        # the EIKCOCTL build provides; compiled with the uikon substitute tree
        # they resolve babitflags.h / centralrepository.h / apparc headers to
        # the uikon substitutes and break.  They get the exact environment
        # build_eikctl.py proves for them.  LafNew.CPP is compiled with the
        # AVKON include tree (it includes AknUtils.h, AknSgcc.h, avkon.hrh,
        # AknNotifySignature.h, featmgr.h, ...).  Every other eikcore source
        # keeps this module's environment unchanged.
        "source_env": {"eikspane.cpp": "eikctl", "eikbtgpc.cpp": "eikctl",
                       "eikspmod.cpp": "eikctl", "lafnew.cpp": "lafnew",
                       "lafenv.cpp": "lafnew"},
        "incs": [UIKON / "coreinc", UIKON / "coresrc", CONE / "inc"],
    },
    "eiksrv": {
        "uid2": 0x1000008D, "uid3": 0x10003A4A,
        "def": UIKON / "eabi" / "EIKSRVU.DEF",
        "srcpath": UIKON / "srvsrc",
        # Port-local observation-only trace copy of the genuine source; the
        # upstream eiksrv.cpp is compiled FROM, never written.  Same mechanism
        # as cone/eikcore's source_override entries (HERE/inc overrides).
        "source_override": {"eiksrv.cpp": HERE / "patched" / "eiksrv.cpp",
                            "EIKNFYSV.CPP": HERE / "patched" / "EIKNFYSV.CPP",
                            "ecom_info_glue.cpp": HERE / "inc" / "ecom_info_glue.cpp"},
        "sources": ["EIKALSRV.CPP", "EIKALSUP.CPP", "EIKNFYSV.CPP",
                    "eiknotapi.cpp", "EIKUNDER.CPP", "eiksrv.cpp",
                    "eiksrv_securedata.cpp",
                    "ecom_info_glue.cpp"],
        "incs": [UIKON / "srvinc", UIKON / "coreinc", CONE / "inc"],
    },
    "eiksrvc": {
        "uid2": 0x1000008D, "uid3": 0x100053B1,
        "def": UIKON / "eabi" / "EIKSRVCU.DEF",
        "srcpath": UIKON / "srvsrc",
        "sources": ["EIKSRVC.CPP"],
        "incs": [UIKON / "srvinc", UIKON / "coreinc", CONE / "inc"],
    },
    # EIKSRVS.MMP: TARGET eiksrvs.exe, TARGETTYPE exe, UID 0x1000008D
    # 0x10003A4A, epocstacksize 0x5000, SOURCEPATH ../srvsrc, one source
    # EIKSRVS.CPP, LIBRARY euser.lib cone.lib eikcore.lib eiksrv.lib
    # (hal.lib is DEBUG-only and compiles out here).  The genuine EIKAPPUI
    # server stub exe: E32Main -> RunServer() renames the thread to
    # EIKAPPUI_SERVER_THREAD_NAME, constructs CEikServEnv (the server-side
    # CEikonEnv) plus CEikServAppUiServer::NewL inside the genuine OOM retry
    # loop, rendezvouses, then runs the environment's active scheduler
    # (ExecuteD).  EXE packing follows the genuine/aknskinsrv
    # AknSkinSrvMain recipe; the import provider set (euser/eikcore/eiksrv,
    # in PROVIDER_DEFS resolution order) is exactly the MMP's LIBRARY line.
    "eiksrvs": {
        "kind": "exe",
        "uid2": 0x1000008D, "uid3": 0x10003A4A,
        "def": None,
        "srcpath": UIKON / "srvsrc",
        "sources": ["EIKSRVS.CPP"],
        # EIKBAKSV.H (included only by EIKSRVS.CPP in this chunk) is written
        # against the genuine BAFL server headers: CBaServBackupSession,
        # TCompletionType, TClosedFile and CBaBackupServer all live in the
        # genuine apputils Baksrv.h, which pulls bsul/clientmessage.h.
        # eiksrvs_inc/ stages symlinks to those two genuine upstream files
        # ahead of the imports/inc resolution shims, the same staging role
        # resources/include/ plays for the rcomp baseline.
        "incs": [HERE / "eiksrvs_inc",
                 UIKON / "srvinc", UIKON / "coreinc", CONE / "inc"],
        # Port-local observation-only trace copy of the genuine source: 8-bit
        # RDebug::Printf traces at the RunServer entry / TRAP / return path.
        # The 16-bit RDebug::Print used elsewhere in this module is silent on
        # this port (the prebuilt genuine EUSER.DLL drops it), so the -6 exit
        # reason seen in the 2026-12-02 17:32 run could not name its leaving
        # site.  Same mechanism as the eiksrv module's patched/eiksrv.cpp.
        "source_override": {"EIKSRVS.CPP": HERE / "patched" / "EIKSRVS.CPP"},
        "stack": 0x5000, "heap_min": 0x1000, "heap_max": 0x100000,
        # The genuine VWSDEF.H/Baksrv.h headers initialises TInt32 uid fields
        # from unsigned literals (KUidCustomCrossCheck={0x80282748}); the
        # reference GCC/EABI build accepts that.  -fpermissive and
        # -Wno-narrowing are the same concessions as the sibling
        # genuine/aknskinsrv and genuine/eikalert builds.
        "extra_flags": ["-fpermissive", "-Wno-narrowing"],
    },
    # EIKBACKUPSRV.MMP: TARGET eikbackupsrv.dll, TARGETTYPE dll, UID
    # 0x1000008D 0x10004904, CAPABILITY TrustedUI ProtServ, deffile
    # EIKBACKUPSRVU.DEF (16 exports; ord 1 = CEikServBackupServer::NewL, the
    # TLibraryFunction Baksrvs.cpp Lookup(1) calls after its TFindThread
    # found a "Wserv" thread -- which this port's window server is, genuine/
    # wserv WSTOP.CPP:1171 renames it), SOURCEPATH ../srvsrc: EIKBAKSV.CPP
    # patchdata.cpp, LIBRARY euser ws32 apparc apgrfx baksrv.  The BAKSRV
    # provider is genuine/baksrv (BAKSRV.DLL, build_baksrv.py); the window
    # list monitoring (CAppShutter/CAppStarter/CAppWatcher via ws32+apparc+
    # apgrfx) is what makes backup close UI apps on a real device.
    "eikbackupsrv": {
        "uid2": 0x1000008D, "uid3": 0x10004904,
        "def": UIKON / "eabi" / "EIKBACKUPSRVU.DEF",
        "srcpath": UIKON / "srvsrc",
        "sources": ["EIKBAKSV.CPP", "patchdata.cpp"],
        # EIKBAKSV.H is written against the genuine BAFL server headers:
        # CBaServBackupSession, TCompletionType, TClosedFile and
        # CBaBackupServer all live in the genuine apputils Baksrv.h, which
        # pulls bsul/clientmessage.h.  The eiksrvs_inc staging already
        # carries those symlinks ahead of the imports/inc resolution shims.
        # eikbackupsrv_inc pins the GENUINE apparchitecture headers
        # (apgwgnam.h above all: the imports/inc substitute lacks
        # Hidden()/FindByDocName/FindByAppUid and the NewLC(caption,uid,
        # captionLen) overload EIKBAKSV.CPP's window-list monitoring uses);
        # the same genuine AARCH/inc tree the apsexe build compiles against.
        "incs": [HERE / "eikbackupsrv_inc", HERE / "eiksrvs_inc",
                 UIKON / "srvinc", UIKON / "coreinc", CONE / "inc"],
        # The genuine apparchitecture + BAFL headers this module compiles
        # against (eikbackupsrv_inc) define the same classes the imports/inc
        # substitutes declare, so the force-included uikon_prefix.h -- which
        # pre-declares those substitutes -- must NOT be applied here
        # (TApaEmbeddabilityFilter would be defined twice).  EIKBAKSV.CPP
        # names every header it needs explicitly.
        "no_prefix": True,
        # The genuine VWSDEF.H/Baksrv.h headers initialise TInt32 uid fields
        # from unsigned literals; the same concessions as eiksrvs.
        "extra_flags": ["-fpermissive", "-Wno-narrowing"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs an image may import from, in resolution order.  EUSER is handled
# separately (ordinals from the genuine gcc .def, so the EUSER ordinal path stays
# byte-compatible with the landed EWSRV/EFSRV/GDI images).
PROVIDER_DEFS = [
    # Libraries this programme compiles: chunk 2's graphics clients and this
    # chunk's UIKON images.  A symbol resolved here becomes a PE2 import bound
    # from that provider's resident DLL by variant/e32load.cpp.
    ("gdi", GDI / "eabi" / "GDI2U.def"),
    ("fbscli", FBS / "eabi" / "FBSCLI2U.DEF"),
    ("bitgdi", BITGDI / "eabi" / "BITGDI2U.DEF"),
    ("cone", CONE / "eabi" / "CONEU.DEF"),
    ("eikcore", UIKON / "eabi" / "EIKCOREU.DEF"),
    ("eiksrvc", UIKON / "eabi" / "EIKSRVCU.DEF"),
    ("eiksrv", UIKON / "eabi" / "EIKSRVU.DEF"),
    # Genuine resident DLLs the rest of the port already builds into
    # genuine/build/, in the order genuine/avkon/build_avkon.py:PROVIDER_DEFS
    # proves.  They are appended after the libraries above so the existing
    # resolutions keep their precedence.  The key is the lower-cased FAT stem
    # the loader derives the provider path from ("ws32" -> \WS32.DLL,
    # variant/e32load.cpp:966), so it must match the resident file name:
    # "centralrepository", never a short alias.
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("ws32", WSERV / "eabi" / "WS322U.DEF"),
    ("bafl", OSS / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("apparc", AARCH / "eabi" / "APPARCU.DEF"),
    ("apgrfx", AARCH / "eabi" / "apgrfx_legacyu.def"),
    ("etext", TXTLOC / "textrendering" / "texthandling" / "eabi" / "ETEXTU.DEF"),
    ("estor", PDATA / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    ("centralrepository", PDATA / "persistentstorage" / "centralrepository" /
     "eabi" / "CENTRALREPOSITORYU.DEF"),
    # Two more resident genuine images the port already builds, which the
    # absent-library stub list used to cover: the plug-in framework
    # (REComSession, CImplementationInformation) and the HAL user library
    # (HAL::Get/Set/GetAll, HalInternal::InitialValue).  ECOM binds 7 EIKSRV
    # symbols and 2 each in CONE/EIKCORE; HAL binds CONE's HAL::Get and
    # EIKCORE's HAL::Set.  Both defs are the positional {eabi} ones their own
    # builds export from -- EComu.def for genuine/build/ECOM.DLL (39 slots,
    # genuine/ecom/build_ecom.py) and halservices/hal/eabi/halu.def for
    # genuine/build/HAL.DLL (6 slots, genuine/providers/hal/build_hal.py) -- so
    # the ordinal carried here is the slot the loader indexes.  Appended last:
    # no symbol already bound to an earlier provider moves.
    ("ecom", OSS / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" /
     "EComu.def"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
    # The genuine AVKON framework provides CAknEnv::ConstructL (ordinal 2804)
    # and CAknEnv::InstallAknEnvAsExtensionL (ordinal 2819), called by the
    # genuine LafNew.CPP just added to EIKCORE.  Without this provider those
    # two calls stay zero-return stubs, CAknEnv::ConstructL never calls
    # CdlEngine::CreateCdlEngineL, and CCdlEngine::Instance panics with
    # ECdlEngPanic_NoEngine.  Appended last so no symbol already bound to an
    # earlier provider changes its ordinal.
    ("avkon", AVKON / "EABI" / "AVKONU.def"),
    # The genuine CDL engine (same provider build_avkon.py proves for AVKON,
    # with the same fix note: without it the CdlEngine calls stay local
    # zero-return stubs).  Needed since lafenv.cpp was compiled into EIKCORE:
    # LafEnv::EditableControlStandardHeight (called from
    # CEikonEnv::ConstructL right after LoadParserListL) asks
    # CdlEngine::GetFunction(AknLayoutScalable_Avkon, cursor_primary_pane)
    # for the genuine layout function and calls the answer -- the local stub
    # returned garbage and the indirect call faulted (measured #PF in
    # EIKSRVS's env construction).  CDLENGINE imports no EIKCORE symbol, so
    # this adds no cycle; appended last so no earlier ordinal changes.
    ("cdlengine", REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources" /
     "layouts" / "cdl" / "CdlEngine" / "EABI" / "CdlEngineU.DEF"),
    # The genuine S60 font provisioning pair (PHASE-14; same images and the
    # same fix note as genuine/avkon/build_avkon.py:PROVIDER_DEFS).  EIKCORE
    # keeps three zero-returning local stubs without them (obj/
    # eikcore_stubs.json): TAknFontId::IsEncodedFont/FontIdForStartupNormalFont
    # (LafEnv::CreateSystemFontsL -> AddStartupFontToSystemFontArrayL for the
    # first-started-app thread) and AknFontProvider::InitializeSystemL
    # (LafEnv::CreateSystemFontsL's first-app system-font initialisation).
    # Both genuine images are resident in genuine/build/ (built by
    # genuine/fontprovider/build_fontprovider.py) and import no EIKCORE
    # symbol, so no cycle; appended last so no already-bound ordinal moves.
    ("fontutils", REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources" /
     "fontsupport" / "fontutils" / "FontUtils" / "EABI" / "FONTUTILSU.DEF"),
    ("fontprovider", REPO / "upstream-symbian" / "oss.FCL.sf.mw.uiresources" /
     "fontsupport" / "fontprovider" / "EABI" / "FONTPROVIDERU.DEF"),
    # The genuine BAFL backup server library (genuine/baksrv/
    # build_baksrv.py -> genuine/build/BAKSRV.DLL, uid3 0x10004901): the
    # CBaBackupServer/CBaServBackupSession bodies the eikbackupsrv module
    # below derives CEikServBackupServer from.  Appended last so no symbol
    # already bound to an earlier provider changes its ordinal; nothing any
    # other module in this chunk stubs appears in baksrv2u.def (verified
    # against every obj/<module>_stubs.json before adding).
    ("baksrv", OSS / "lowlevellibsandfws" / "apputils" / "eabi" /
     "baksrv2u.def"),
]

STUB_HEADER = """/* Generated by genuine/uikon/build_uikon.py: link stubs for symbols that the
   genuine sources call but that no genuine object in this image defines -- the
   bodies live in libraries the tree does not contain (clock, fepbase, uiklaf,
   egul, viewcli, media, c32, alarm, ...).  Each stub is a distinct, named
   symbol that returns KErrNone/zero; see obj/{module}_stubs.json. */
"""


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
    # Genuine-header pins first: create the imports/inc symlinks when
    # missing, then drop any stale casefold symlinks for the pinned names so
    # the include order (INC_GEN before imports/inc) cannot shadow them.
    for name, src in HEADER_PINS.items():
        link = IMPORTS / "inc" / name
        if not link.exists() and not link.is_symlink() and src.exists():
            link.symlink_to(src.resolve())
    override_lower = {n.lower() for n in OVERRIDE_NAMES}
    for sub in ("", "graphics", "ecom", "uikon"):
        d = INC_GEN / sub
        if not d.is_dir():
            continue
        for stale in list(d.iterdir()):
            if stale.is_symlink() and stale.name.lower() in override_lower:
                stale.unlink()
    for sub, dirs in CASEFOLD_DIRS.items():
        target_dir = INC_GEN / sub
        target_dir.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if not srcdir.is_dir():
                continue
            files += sorted((f for f in srcdir.iterdir()
                             if f.is_file() and f.name.lower() not in OVERRIDE_NAMES),
                            key=lambda p: p.name)
        # Exact spellings claim their own name first, then case-folded aliases
        # fill in what is left.  Without that precedence a file and a
        # differently-cased twin collide on the folded name and readdir() order
        # decides -- which is how <apfdef.h> could silently resolve to the empty
        # APFDEF.H placeholder instead of the real header.
        for f in files:
            link = target_dir / f.name
            if not link.exists() and not link.is_symlink():
                link.symlink_to(f.resolve())
        for f in files:
            # case-insensitive spelling, "case preserved, extension lowercased"
            # (COECNTRL.H -> COECNTRL.h) which is how the genuine sources spell
            # their quoted includes, and the fully upper-cased spelling
            # (apfdef.h -> APFDEF.H, which EIKAPP.CPP includes).
            for alias in (f.name.lower(), f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix, f.stem.lower() + f.suffix.lower(),
                          f.stem.upper() + f.suffix.upper()):
                link = target_dir / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())


def includes_for(mod):
    return list(mod["incs"]) + [INC_GEN, IMPORTS / "inc"] + list(gb.GENUINE_INCLUDES)


def eikctl_compile_env():
    """The compile environment build_eikctl.py proves for the EIKCOCTL
    coctlsrc bodies: its casefold include tree (the AVKON/AknLayout/AknSkins/
    genuine-centralrepository headers the uikon tree does not carry, resolved
    in the order eikcoctl was built with), its generated prefix header, its
    two feature defines (eikspane.cpp reads the RD_FULLSCREEN_WALLPAPER layer
    enumerators) and the two flags its own compile_all adds."""
    if str(PORT / "genuine" / "eikctl") not in sys.path:
        sys.path.insert(0, str(PORT / "genuine" / "eikctl"))
    import build_eikctl as be
    if not be.PREFIX.exists() or not (be.INC_GEN / "eikspane.h").is_symlink():
        be.build_include_tree()
        be.PREFIX.write_text(be.PREFIX_HEADER)
    # Genuine store-header pins ahead of the eikctl tree: the eikctl
    # substitute s32stor.h includes <s32share.h>, which this build resolves
    # to the genuine pinned S32SHARE.H; the genuine s32file.h that chain
    # then reaches needs TRead/TWrite/MExternalizer<TStreamRef> from the
    # genuine s32strm.h, not the eikctl substitute.  Pin the whole genuine
    # store set first so the chain is consistent -- the same pin set
    # HEADER_PINS already proves for the uikon modules, and the same
    # fix pattern build_eikdlg.py uses.
    pins = HERE / "store_pins"
    pins.mkdir(exist_ok=True)
    for name, src in HEADER_PINS.items():
        link = pins / name
        if not link.exists() and not link.is_symlink() and src.exists():
            link.symlink_to(src.resolve())
    return ([pins] + be.includes_for(), be.PREFIX,
            ["RD_FULLSCREEN_WALLPAPER", "RD_SCALABLE_UI_V2"],
            list(gb.COMPILE_FLAGS) + ["-Wno-narrowing", "-fpermissive"])


def lafnew_compile_env():
    """The compile environment that builds genuine uiklaf/LafNew.CPP.

    uiklaf is a library this tree does not build as its own image, so the one
    source that carries the CDL-entry hooks is compiled into EIKCORE.  Its
    includes/prefix/feature macros are the ones genuine/avkon/build_avkon.py
    proves for the same AvKon headers (AknUtils.h, AknSgcc.h, avkon.hrh,
    AknNotifySignature.h, featmgr.h, ...), reused here rather than copied.
    """
    avkon_dir = PORT / "genuine" / "avkon"
    if str(avkon_dir) not in sys.path:
        sys.path.insert(0, str(avkon_dir))
    import build_avkon as ba
    if not ba.AVKON_PREFIX.exists() or not (ba.INC_GEN / "eikctl.rsg").exists():
        ba.build_include_tree()
        ba.AVKON_PREFIX.write_text(ba.PREFIX_HEADER)
    return (ba.includes_for(), ba.AVKON_PREFIX,
            sorted(ba.MMP_DEFAULT_MACROS),
            list(gb.COMPILE_FLAGS) + ["-Wno-narrowing", "-fpermissive"])


def compiler_for(src):
    if src.suffix.upper() in (".CPP", ".CC", ".CXX", ".C"):
        return "g++"
    return gb.compiler_for(src)


def compile_one(src, obj, incs, defines, flags=None, prefix=None):
    cmd = [compiler_for(src)] + (flags or gb.COMPILE_FLAGS)
    if prefix is not False:
        cmd += ["-include", str(prefix or (IMPORTS / "uikon_prefix.h"))]
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", src, "-o", obj]
    if os.environ.get("UIKON_VERBOSE"):
        print(f"[cmd] {' '.join(str(c) for c in cmd)}", flush=True)
        with open(f"/tmp/uikon_cmd_{os.path.basename(str(src))}.json", "w") as fh:
            json.dump([str(c) for c in cmd], fh)
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


def compile_plain(src, obj):
    """Compile a port source with the stock genuine_build environment and no
    force-included UIKON prefix (EXE startup: user/start.S, user/runtime.c)."""
    cmd = [gb.compiler_for(src)] + list(gb.COMPILE_FLAGS)
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")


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


def euser_ordinals():
    """name -> 1-based EUSER ordinal, from the genuine gcc EABI def."""
    return {name: ordinal for ordinal, name in
            gb.parse_def(EKA / "bx86gcc" / "euseru.def")}


def provider_exports():
    """[(provider, {symbol: ordinal})] for every def in PROVIDER_DEFS.

    A def path that does not exist is a hard error, never a skipped provider:
    skipping would quietly demote that provider's exports to zero-return link
    stubs, which reads in obj/<module>_stubs.json exactly like "the library is
    absent" -- an indistinguishable, silent loss of genuine bindings.
    """
    missing = [f"{key} {deff}" for key, deff in PROVIDER_DEFS
               if not deff.exists()]
    if missing:
        raise SystemExit("PROVIDER_DEFS names .def files this tree does not "
                         "carry:\n  " + "\n  ".join(missing))
    return [(key, {n: o for o, n in gb.parse_def(deff)})
            for key, deff in PROVIDER_DEFS]


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", path, "-o", obj).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def text_end(elf):
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40) for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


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


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


ENTRY_STUB = """
/* Generated by genuine/uikon/build_uikon.py: DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""


def build_module(name, mod, euser, compile_only=False, extra_sources=()):
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES) + list(mod.get("defines", []))
    # imports/dll_tls.cpp keys Dll::Tls/SetTls on the image's own UID3: the
    # genuine EUSER TLS slot is per-module, and one shared key value let every
    # UIKON image read and write the same per-thread slot.
    defines.append(f"UIKON_TLS_IMAGE_KEY={mod['uid3']:#x}")
    # Port-owned overrides: a genuine source copied into qemu-port/ so the
    # x86 port bridge can be applied without writing into read-only
    # upstream-symbian/.  EIKENV.CPP registers genuine LAf resource files
    # that are absent-library stubs in this build.  EIKRUTIL.CPP traps the
    # CreateColorArrayLC resource-reader steps: the indirect colour-list
    # resource is absent on this port, and upstream panics USER 7
    # (ETDes16BadDescriptorType) building the reader from the bogus id.
    overrides = mod.get("source_override", {})
    sources = [overrides.get(s, mod["srcpath"] / s) for s in mod["sources"]] + \
        list(mod.get("extra", [])) + list(extra_sources)
    if mod.get("kind") == "exe":
        # EXE: the port startup (user/start.S: _start -> app_main ->
        # process_exit; user/runtime.c) plus this chunk's glue calling the
        # genuine E32Main.  The DLL port glue (dll_tls/newdelete) is NOT
        # linked into an EXE, exactly as the genuine device build links an
        # exe against euser/cone/eikcore/eiksrv only.
        sources += [HERE / "eiksrvs_glue.cpp",
                    PORT / "user" / "start.S",
                    PORT / "user" / "runtime.c"]
    else:
        sources += sorted(IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    source_env = mod.get("source_env", {})
    eikctl_env = None
    lafnew_env = None
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        if mod.get("kind") == "exe" and src.parent == (PORT / "user"):
            # Port startup: no force-included UIKON prefix (the same recipe
            # as genuine/aknskinsrv's EXE startup compile).
            compile_plain(src, obj)
            objs.append(obj)
            continue
        env = source_env.get(src.name.lower())
        if env == "eikctl":
            if eikctl_env is None:
                eikctl_env = eikctl_compile_env()
            eincs, eprefix, edefines, eflags = eikctl_env
            compile_one(src, obj, eincs, defines + edefines, eflags, eprefix)
        elif env == "lafnew":
            if lafnew_env is None:
                lafnew_env = lafnew_compile_env()
            lincs, lprefix, ldefines, lflags = lafnew_env
            compile_one(src, obj, lincs, defines + ldefines, lflags, lprefix)
        else:
            compile_one(src, obj, incs, defines,
                         list(gb.COMPILE_FLAGS) + list(mod.get("extra_flags", [])),
                         False if mod.get("no_prefix") else None)
        objs.append(obj)

    undef = undefined_in(objs) - defined_symbols(objs)
    providers = provider_exports()
    order = {key: index for index, (key, _) in enumerate(PROVIDER_DEFS)}
    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":
            continue                                   # libgcc
        if sym in euser:
            imports.append((sym, "euser", euser[sym]))
            continue
        for key, table in providers:
            if key != name and sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} stubs={len(stubs)}")
    if compile_only:
        for s in stubs:
            print(f"    stub {s}")
        return None

    if mod.get("kind") == "exe":
        return link_and_pack_exe(name, mod, objs, imports, stubs)

    exports = gb.parse_def(mod["def"])
    mapping = dict(mod.get("export_map", {}))
    defined = defined_symbols(objs)
    missing = [(o, n) for o, n in exports if mapping.get(n, n) not in defined]

    # Traps keep every unimplemented export slot at its genuine ordinal.  A few
    # genuine defs repeat a name at several ordinals (placeholder entries such
    # as CONEU.DEF's "Absentee1"); one trap symbol serves every slot with that
    # name, so the asm is emitted once per distinct name.
    traps = missing
    extra_objs = []
    if traps:
        body = ["/* Generated by genuine/uikon/build_uikon.py: unimplemented "
                "genuine export slots. */\n.section .text\n"]
        seen = set()
        for ordinal, exp in traps:
            if exp in seen:
                continue
            seen.add(exp)
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name, "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
        indent=1) + "\n")
    print(f"[{name}] {len(traps)} export slot(s) with no implementing symbol "
          f"(trapped at their genuine ordinal)")

    # Link stubs for the absent libraries, one named symbol each.
    stub_obj = write_asm(OBJ / f"{name}_stubs.S", stub_body(name, stubs))
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": stubs}, indent=1) + "\n")

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run("gcc", "-m32", "-c", pad, "-o", pad_obj).returncode:
        raise SystemExit(f"[{name}] export pad asm failed")

    entry_obj = write_asm(OBJ / f"{name}_entry.S", ENTRY_STUB)
    thunk_body = ['/* Generated by genuine/uikon/build_uikon.py: PE2 import '
                  'thunks, one per import slot. */\n.section .text\n']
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

    script = HERE / "link_dll_uikon.ld"      # ../link_dll.ld + dropped .init_array
    all_objs = [entry_obj] + objs + [thunk_obj, stub_obj, pad_obj] + extra_objs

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
    for ordinal, exp in exports:
        sym = mapping.get(exp, exp)
        if sym not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF symbol "
                             f"{sym!r} not found")
        target = symbols[sym][0] - CODE_BASE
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


def link_and_pack_exe(name, mod, objs, imports, stubs):
    """EXE link+pack, the genuine/aknskinsrv AknSkinSrvMain recipe: the port
    startup objects provide _start (user/start.S -> app_main -> process_exit),
    there is no export directory and no KImageDll flag, uid1 is
    KExecutableImageUidValue, and the MMP's epocstacksize/epocheapsize are
    stamped (pack_multi hardcodes 8192/4096/1048576)."""
    extra_objs = []
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")
    if stubs:
        stub_obj = write_asm(OBJ / f"{name}_stubs.S", stub_body(name, stubs))
        extra_objs.append(stub_obj)
        print(f"[{name}] WARNING: {len(stubs)} zero-returning stub(s) linked "
              f"into an EXE (obj/{name}_stubs.json): {sorted(stubs)}")

    thunk_body = ['/* Generated by genuine/uikon/build_uikon.py: PE2 import '
                  'thunks, one per import slot. */\n.section .text\n']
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
    for key, ords in blocks:
        print(f"[{name}] import block {key}: {len(ords)} slot(s)")

    script = HERE / "link_exe_eiksrvs.ld"
    all_objs = objs + [thunk_obj] + extra_objs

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
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    entry, = struct.unpack_from("<I", elf.read_bytes(), 24)
    if symbols.get("_start", (None, 0))[0] != entry:
        raise SystemExit(f"[{name}] ELF entry {entry:#x} is not _start")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KExecutableImageUidValue, mod["uid2"],
                     mod["uid3"],
                     uid_checksum(KExecutableImageUidValue, mod["uid2"],
                                  mod["uid3"]))
    # E32 header: heap minimum, heap maximum, stack (the MMP's
    # epocstacksize 0x5000; EIKSRVS.MMP sets no epocheapsize, so the genuine
    # exe defaults 0x1000/0x100000 apply).
    struct.pack_into("<3i", blob, 56, mod.get("heap_min", 4096),
                     mod.get("heap_max", 1048576), mod.get("stack", 8192))
    code_off, = struct.unpack_from("<I", blob, 100)
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.EXE"
    out.write_bytes(blob)
    print(f"[{name}] imports={len(imports)} exports=0 (EXE) "
          f"stack={mod.get('stack', 8192):#x} iat={iat_start:#x} "
          f"-> {out} ({len(blob)} bytes)")
    return out


def stub_body(module, symbols):
    body = [STUB_HEADER.replace("{module}", module), ".section .text\n"]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    # Trap target for unimplemented genuine export slots: the pushing stub
    # leaves the ordinal in the last stack word, so a debugger or the kernel
    # exception dump names the slot.  int3 + a spin is loud, not silent.
    body.append(".globl E32MissingExportTrap\n"
                ".type E32MissingExportTrap, @function\n"
                "E32MissingExportTrap:\n"
                "    int3\n"
                "9:  jmp 9b\n"
                ".size E32MissingExportTrap, .-E32MissingExportTrap\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default all five)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    modules = args.module or ["cone", "eikcore", "eiksrv", "eiksrvc",
                              "eiksrvs", "eikbackupsrv"]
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
