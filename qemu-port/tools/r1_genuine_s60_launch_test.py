#!/usr/bin/env python3
"""r1_genuine_s60_launch_test.py -- diagnostic S60 launch-chain harness.

NOT a gate row: this is a diagnostic harness.  It reuses the
r1_genuine_gui_boot_test.py QEMU/FAT/eshell harness pattern (same disk
geometry, same kernel, same QEMU command line, same flock slot) and adds a
prompt-driving phase: after the boot chain (EFILE -> ESTART -> EWSRV ->
FBSERV -> WSERV -> ESHELL, auto-launched by kGenuineBootList) reaches the
serial prompt, it types the genuine S60 server/app images at the prompt in
dependency order and reports each launch result from the log's own lines.

Typed commands (kernel-shell Exec syntax: a bare FAT name, exactly like the
`guishell` typing in tools/r1_qemu_smoke.py / r1_genuine_gui_boot_test.py):

  1. CENTRALREPOSITORYSRV.E32   central repository (early; the UI layer reads
                                repo keys during init)
  2. APSEXE.EXE                 apparc recogniser/app-info slave
  3. HSAPPLAUNCHER.E32          homescreen application launcher
  4. HSAPPLICATION.E32          homescreen application

ECOMSERVER.E32 is not typed any more: kGenuineBootList starts it before
FBSERV/WSERV (the genuine SysStartup ordering) because WSERV's plugin manager
resolves its render-stage factories through REComSession at construction time
and cannot wait for a typed launch.

--no-homescreen types commands 1-2 only: the AvKon prerequisite chain.  The
homescreen apps consume that chain, they do not precede anything in it, and
HSAPPLICATION.E32 page-faults inside its own database lookup today (wild cr2
after the repository lookup answers -28), which kills the chain before an app
the caller actually wants to see can be typed.  AKNSKINSRVMAIN.EXE is not
typed at all: BCTESTPANE's rebuilt appui calls BaseConstructL(0) instead of
BaseConstructL(EAknEnableSkin), so AknsUtils::InitSkinSupportL is never
reached and nothing connects to "!AknSkinServer"; the server itself dies with
a #PF and, while dying, holds the console so the next typed command is never
consumed.
Omitting them narrows what is launched; nothing is faked, no marker is written
by the harness.  The full chain still types every LAUNCH_STAGE member.

Per command the harness segments the serial log and reports the kernel
shell's own markers (variant/kern_shell.cpp Exec):

    <NAME> started (user process, pid=N)   launch succeeded
    <NAME>: not found                      FatReadPath miss
    <NAME> (<errname>)                     E32Run failed

plus any panic/exception/fault line and loader complaint
(`e32run: provider <k> unavailable r=`, `e32run: ordinal N out of range`,
`e32run: single-owner: ...`) inside that command's segment, printed with
exact text.

--dry-run prints the staged set, the typed commands and the feeder timing,
and boots nothing.  Real runs serialise under flock(qemu-port/.sybian/
qemu-slot.lock) with LD_LIBRARY_PATH and R1_FS_CHANNEL removed from the
environment.

Exit 0 = every command got a launch marker and the log is fault-free;
Exit 1 = at least one FAIL, or at least one BLOCKED row (a refusal/untested
command is never a success; RESULT prints which of FAIL/BLOCKED/PASS).
"""
import argparse
import fcntl
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
KERNEL = PORT / "build" / "kernfull.elf"
EUSER = PORT / "EUSER.DLL"
GEN = PORT / "genuine" / "build"
LOCK = PORT / ".sybian" / "qemu-slot.lock"
S60_MANIFEST = PORT / "s60stage" / "manifest.json"
RESOURCE_MANIFEST = PORT / "resources" / "manifest.json"
GRAPHICS_MANIFEST = PORT / "graphics" / "manifest.json"

OUTDIR = Path("/tmp/opencode")
DISK = OUTDIR / "genuine_s60_launch.img"
FSIMG = OUTDIR / "genuine_s60_launch_fs.img"
LOG = OUTDIR / "genuine_s60_launch.log"

# 96 MiB volume at the same geometry the phone-UI harness proved (PART_SECTORS
# 196608, DISK_MB 128): the former 32 MiB volume (65536 sectors) formatted as
# FAT32 with only 64496 data clusters -- below the FAT32 minimum of 65525
# (fsck.fat: "Filesystem is FAT32 ... but has only 64496 clusters, less than
# the required minimum of 65525") -- never mounted the genuine EFAT32 FSY,
# so the boot fell back to the kernel-side variant/fat32.cpp reader: WSERV's
# WSINI.INI lookup answered KErrCorrupt/-20 and KErrNotReady/-18 instead of
# KErrPathNotFound/-12 and r=0 (measured: this harness's boots vs the
# phone-UI harness's identical kernel/EFILE.E32 on the 96 MiB image, and
# keyfix_launch2.log shows the same WSERV EWsPanicFailedToInitialise death
# long before the aknnotpi work), killing WSERV at boot and with it every
# EIKSRVS step this harness exists to verify.  2048 + 196608 = 198656
# sectors fits the 128 MiB disk; the staged set (~9.3 MiB + the resource
# closure) leaves ample headroom.
DISK_MB = 128
PART_START_LBA = 2048
PART_SECTORS = 196608
FS_SIZE = PART_SECTORS * 512
OFFSET_BYTES = PART_START_LBA * 512

BOOT_WAIT = 12.0        # prompt appears after the boot list (boot test: ~4.5s)
CMD_GAP = 6.0           # seconds between typed commands (server init time)
TAIL_WAIT = 10.0        # keep collecting after the last command

# Boot-list chain, in kGenuineBootList order (same staging as
# r1_genuine_gui_boot_test.py; EFSRV/E32STRT aliases never staged).
BOOT_STAGE = [
    ("EFILE", GEN / "EFILE.E32", "EFILE.E32"),
    ("ESTART", GEN / "estart_.E32", "ESTART.E32"),
    ("EWSRV", GEN / "EWSRV.E32", "EWSRV.E32"),
    ("FBSERV", GEN / "FBSERV.E32", "FBSERV.E32"),
    ("WSERV", GEN / "WSERV.E32", "WSERV.E32"),
    # Genuine !EikAppUiServer: it is staged here for image completeness but is
    # typed from the ESHELL prompt in LAUNCH_STAGE, after CENTRALREPOSITORYSRV
    # -- at boot it left with reason=-1 on !CentralRepository and
    # !ecomserver session misses (ecomserver itself now comes up from the
    # boot list before WSERV).  Its CEikServAppUiServer::ConstructL
    # reads R_EIK_FEP_DEFAULT_DATA (uikon/srvsrc/eiksrv.cpp:121) from the eikon
    # private resource file, which CEikonEnv::InitPrivateResourceFileL registers
    # as C:\\resource\\uiklaf\\eikpriv.rsc (genuine/uikon/inc/EIKENV.CPP:1639);
    # that resource is staged below as UIKLAF_EIKPRIV_RSC, compiled from the
    # genuine upstream EIKPRIV.RSS.
    ("EIKSRVS", GEN / "EIKSRVS.EXE", "EIKSRVS.EXE"),
    ("ESHELL", GEN / "etshell_.E32", "ESHELL.E32"),
]

# Resident provider DLLs the chain imports (core set from the boot test).
CORE_DLL_STAGE = [
    ("EUSER", EUSER, "EUSER.DLL"),
    ("EFSRV", GEN / "EFSRV.DLL", "EFSRV.DLL"),
    ("GDI", GEN / "GDI.DLL", "GDI.DLL"),
    ("BITGDI", GEN / "BITGDI.DLL", "BITGDI.DLL"),
    ("FBSCLI", GEN / "FBSCLI.DLL", "FBSCLI.DLL"),
    ("SCDV", GEN / "SCDV.DLL", "SCDV.DLL"),
    ("WS32", GEN / "WS32.DLL", "WS32.DLL"),
    ("CONE", GEN / "CONE.DLL", "CONE.DLL"),
    ("EIKCORE", GEN / "EIKCORE.DLL", "EIKCORE.DLL"),
    ("EIKSRV", GEN / "EIKSRV.DLL", "EIKSRV.DLL"),
    ("EIKSRVC", GEN / "EIKSRVC.DLL", "EIKSRVC.DLL"),
    ("HAL", GEN / "HAL.DLL", "HAL.DLL"),
    ("SG", GEN / "SG.DLL", "SG.DLL"),
    ("WSGRAPHICDRAWER", GEN / "WSGRAPHICDRAWER.DLL", "WSGRAPHICDRAWER.DLL"),
    ("FNTSTR", GEN / "FNTSTR.DLL", "FNTSTR.DLL"),
    ("ESTOR", GEN / "ESTOR.DLL", "ESTOR.DLL"),
]

# Every remaining manifest image, so ECOM plug-ins and S60 libraries can
# load at runtime (same manifest pass as the boot test).
def _manifest_stage():
    try:
        man = json.loads(S60_MANIFEST.read_text())
    except (OSError, ValueError):
        return []
    build = PORT / man.get("build_dir", "genuine/build")
    staged = {str(Path(p).resolve()) for _, p, _ in BOOT_STAGE + CORE_DLL_STAGE}
    out = []
    for img in man["images"]:
        src = build / img["file"]
        # Images that do not live under build_dir (e.g. the S60 app EXEs kept
        # beside their own builder) carry a port-relative path in `file`.
        if not src.exists():
            alt = PORT / img["file"]
            if alt.exists():
                src = alt
        if not src.exists() or str(src.resolve()) in staged:
            continue
        staged.add(str(src.resolve()))
        # `file` may be a path; the FAT name must be a bare root name so the
        # shell can launch it by typing that name.
        out.append((img["name"], src, img.get("fat_name", img["file"])))
    return out


# Manifest-listed passive data (same pass as the boot test):
# resources/manifest.json (.rsc/.rsg -> \resource) and graphics/manifest.json
# (genuine S60 .png artwork -> \graphics).  Data files only: never part of the
# typed launch chain.
def _resource_stage():
    out = []
    try:
        man = json.loads(RESOURCE_MANIFEST.read_text())
    except (OSError, ValueError):
        man = {}
    for key, ent in man.items():
        for kind in ("rsc", "rsg"):
            name = ent.get(kind) if isinstance(ent, dict) else None
            src = PORT / "resources" / name if name else None
            if src is not None and src.exists():
                # ECOM registration resources must live under \resource\plugins\
                # (RegistryData.h:64); a manifest entry can override the default
                # \resource\<name> destination with <kind>_fat.
                fat = ent.get(kind + "_fat", "resource/" + name)
                out.append((key.upper(), src, fat))
        # Entries carrying a `fat_name` stage under that bare volume-root name
        # instead of \resource: WSINI.INI is opened by CIniFile::ConstructL
        # (nonnga SERVER/INIFILE.CPP) through TFindFile::FindByPath, and
        # DoFindByPath probes the current directory (the volume root) before
        # it walks the \SYSTEM\DATA\ search path -- sfsrv/cl_find.cpp.
        name = ent.get("file") if isinstance(ent, dict) else None
        fat = ent.get("fat_name") if isinstance(ent, dict) else None
        if name and fat:
            src = PORT / "resources" / name
            if src.exists():
                out.append((key.upper(), src, fat))
    try:
        gman = json.loads(GRAPHICS_MANIFEST.read_text())
    except (OSError, ValueError):
        gman = {}
    for ent in gman.get("assets", []):
        out_rel = ent.get("output", "") if isinstance(ent, dict) else ""
        if not out_rel.lower().endswith(".png"):
            continue
        src = PORT / "graphics" / out_rel
        if src.exists():
            out.append((Path(out_rel).stem.upper(), src,
                        "graphics/" + Path(out_rel).name))
    return out


RESOURCE_STAGE = _resource_stage()

# Genuine application resource file.  CEikApplication::ResourceFileName()
# (uikon/coresrc/EIKAPP.CPP:75) builds \Resource\Apps\<exe>.rsc; with
# ENoAppResourceFile BCTESTPANE skipped EIK_APP_INFO and died in
# CArrayFixBase::At (E32USER-CBase 21) before any AvKon chrome was drawn.
# Appended AFTER _resource_stage() so the manifest test still sees that
# function derive only from resources/ + graphics/.
RESOURCE_STAGE += [
    ("BCTESTPANE_APP_RSC",
     PORT / "genuine" / "bctestpane" / "obj" / "bctestpane.rsc",
     "resource/apps/bctestpane.rsc"),
    # Genuine UIKLAF compiled resources (uiklaf migration outputs), staged at
    # \resource\uiklaf\ where the EIKCORE/EIKCTL resource readers find them.
    ("UIKLAF_EIKCORE_RSC",
     PORT / "genuine" / "uiklaf" / "obj" / "eikcore.rsc",
     "resource/uiklaf/eikcore.rsc"),
    ("UIKLAF_EIKPRIV_RSC",
     PORT / "genuine" / "uiklaf" / "obj" / "eikpriv.rsc",
     "resource/uiklaf/eikpriv.rsc"),
    # Genuine EIKSRVUI server-UI resource.  CEikServAppUi::ConstructL opens
    # z:\resource\eiksrvui.rsc (EIKSRVUI.CPP:146 KResFileName, :947-948
    # BaflUtils::NearestLanguageFile + CCoeEnv::AddResourceFileL) and leaves
    # KErrNotFound when the file is absent, killing EIKSRVS.EXE inside its
    # RunServer TRAP before !EikAppUiServer is ever published (observed:
    # TFsEntry::DoRequestL path='\resource\eiksrvui.rsc' r=-18 then
    # "RunServer after TRAP error=-1").  The port's Z:->C: redirect resolves
    # the name against C:\resource\eiksrvui.rsc; stage the compiled resource
    # the EIKSRVUI builder (genuine/eikalert) already produced.
    ("EIKSRVUI_RSC (server UI resource, CEikServAppUi::ConstructL)",
     PORT / "genuine" / "eikalert" / "obj" / "eiksrvui.rsc",
     "resource/eiksrvui.rsc"),
    # The genuine AVKON notifier-controller resource file:
    # CAknNotifierController::ConstructL (AknNotifierControllerPlugin.cpp:41,
    # 125-128) opens z:\resource\aknnotpi.rsc (KRESOURCEFILE) through
    # BaflUtils::NearestLanguageFile + CCoeEnv::AddResourceFileL, one step
    # past the eiksrvui.rsc add, and leaves KErrNotFound when the file is
    # absent -- the measured EIKSRVS.EXE death after the WS32 #PF fix
    # (ConstructL leaves at :41/:128).  Built from the unmodified upstream
    # uifw/AknGlobalUI/notpisrc/aknnotpi.rss (NAME TNFP, 79 resources) by
    # genuine/eikalert/build_aknnotpi_rsc.py; the port's Z:->C: redirect
    # resolves the name against C:\resource\aknnotpi.rsc.
    ("AKNNOTPI_RSC (notifier-controller resource, CAknNotifierController::ConstructL)",
     PORT / "genuine" / "build" / "AKNNOTPI.RSC",
     "resource/aknnotpi.rsc"),
    # The genuine AvKon anim-dll key-event map: CAknKeyEventMap::ConstructL
    # (uifw/AvKon/animdllsrc/AknKeyEventMap.cpp:36 KAknKeyTableRsc
    # z:\resource\AknKeyEventMap.rsc) runs inside the AknAnimDll.Dll load
    # step CEikServAppUi::ConstructL performs right after the KeySound
    # server launch (EIKSRVUI.CPP:994-1008).  Built from the unmodified
    # upstream appsupport/coreapplicationuis/kefmapper/data/
    # AknKeyEventMap.rss (NAME KEF, 2 resources) by
    # genuine/avkon/build_aknkeyeventmap_rsc.py and staged in the same pass
    # so the known next blockers (KeySoundServer, animation dll) find the
    # resource closure already in place.
    ("AKNKEYEVENTMAP_RSC (anim-dll key-event map, CAknKeyEventMap::ConstructL)",
     PORT / "genuine" / "build" / "AKNKEYEVENTMAP.RSC",
     "resource/aknkeyeventmap.rsc"),
]

# AppArc application registration resources.  AppArc discovers these only in
# its own search path \private\10003a3f\apps\ (apparc aplappregfinder.cpp
# KAppRegRscSearchPath); a genuine AvKon app staged without its registration
# resource leaves the app list empty and dies at startup (BCTESTPANE:
# E32USER-CBase 21).  The compiled resource comes from the app's own builder
# (genuine/bctestpane/obj/bctestpane_reg.rsc; UID3 0x2000475A matches the
# BCTESTPANE.E32 image above).
APPARC_REG_STAGE = [
    ("BCTESTPANE_REG (AppArc registration resource)",
     PORT / "genuine" / "bctestpane" / "obj" / "bctestpane_reg.rsc",
     "private/10003a3f/apps/bctestpane_reg.rsc"),
    # Genuine aplappregfinder.cpp scans private\10003a3f\apps\ only on ROM
    # drives; a non-ROM drive is scanned at private\10003a3f\import\apps\
    # instead (aplappregfinder.cpp:263, 288-291).  C: is this port's only
    # FAT volume and is non-ROM, so the registration resource above is never
    # found there and CEikApplication::PreDocConstructL leaves KErrNotFound
    # (EIKAPP.CPP:143).  Stage the same compiled resource at the import path
    # the genuine scan actually reads.
    ("BCTESTPANE_REG_IMPORT (AppArc registration resource, non-ROM import path)",
     PORT / "genuine" / "bctestpane" / "obj" / "bctestpane_reg.rsc",
     "private/10003a3f/import/apps/bctestpane_reg.rsc"),
    # The genuine resolver locates the application binary under \sys\bin\
    # (aplappinforeader.cpp:35, 835); stage a copy of the same image under its
    # executable name.  The root BCTESTPANE.E32 staging (s60stage/manifest.json)
    # stays untouched: the harness types that FAT name directly.
    ("BCTESTPANE_SYSBIN (AppArc resolver binary, sys/bin copy)",
     PORT / "genuine" / "bctestpane" / "BCTESTPANE.E32",
     "sys/bin/bctestpane.exe"),
    # ECOM's CRegistryData::CDllData::SaveSecurityInfoL() calls
    # RLibrary::GetInfo("C:\\sys\\bin\\<dll>") before admitting a plug-in to
    # the registry.  The genuine CDL layout package is staged at the volume
    # root (the CDL watcher derives C:<uid>.dll from the impl UID), so add the
    # sys/bin copy ECOM insists on without moving the root one.
    ("10281F13_SYSBIN (ECOM security-check copy, sys/bin)",
     PORT / "genuine" / "build" / "10281F13.DLL",
     "sys/bin/10281F13.DLL"),
    # CCdlEcomReg.cpp builds \resource\cdl\<uid>_cdl_detail.rsc from the
    # implementation UID reported by ECOM.  Without it the watcher reports a
    # DLL with no customisations and CDL panics NoInstanceLoaded.  This .rsc
    # is RCOMP output of the genuine Nokia 10281f13_cdl_detail.rss.
    ("10281F13_CDL_DETAIL (watcher detail resource)",
     PORT / "resources" / "10281f13_cdl_detail.rsc",
     "resource/cdl/10281F13_cdl_detail.rsc"),
    # Second genuine CDL plug-in: AknLayout (0x101fe1dd) lives in 101FE2AA.
    ("101FE2AA_REG (ECOM registration resource)",
     PORT / "resources" / "101fe2aa.rsc",
     "resource/plugins/101fe2aa.rsc"),
    ("101FE2AA_CDL_DETAIL (watcher detail resource)",
     PORT / "resources" / "101fe2aa_cdl_detail.rsc",
     "resource/cdl/101FE2AA_cdl_detail.rsc"),
]

# The WSERV standard render-stage plugin (genuine/stdplugin/
# build_stdplugin.py -> 2001B70B.DLL, the stdplugin.mmp package): ECOM pairs
# the registry resource (staged via resources/manifest.json as
# resource/plugins/2001b70b.rsc) with a same-name image under \sys\bin\,
# and CRegistryData::CDllData::SaveSecurityInfoL() RLibrary::GetInfo reads
# exactly that path before admitting the plugin (the same security-check
# copy pattern as 10281F13_SYSBIN above).  Without the plugin,
# CScreenRedraw::ConstructL leaves iRenderStages NULL and the first
# scheduled redraw kills WSERV (measured: wild vcall at WSERV+0x191d2,
# KERN-EXEC -2).
STDPLUGIN_STAGE = [
    ("2001B70B_SYSBIN (ECOM security-check copy, sys/bin)",
     PORT / "genuine" / "build" / "2001B70B.DLL",
     "sys/bin/2001B70B.DLL"),
]

# Genuine Central Repository text repositories, staged on the FAT volume at
# the path the genuine CENTRALREPOSITORYSRV scans: <sysdrive>:\Private\10202BE9\
# (genuine UID3 0x10202BE9), .cre then .txt (srvres.cpp:299,
# obsrvr_noc.cpp:608-625/682-707).  Byte-identical copies of the 5800 ROM
# centrep files (assets/cenrep/, extracted from the ROFS image).  Without
# 10272618.txt CRepository::NewLC(0x10272618) in EIKSRVS leaves KErrNotFound
# (uikon/srvsrc/eiksrv.cpp:132); the other three are read on the CONE/AvKon
# startup path.
#
# 2001844B (the AVKON testability-hooking repository KCRUidTasHooking) is the
# one exception to "byte-identical ROM copy": neither the 5800 core ROM nor
# its RPKG ships it (measured: rom_extract --list of SYM.ROM and SYM.RPKG, no
# 10202BE9\2001844B entry), and without it CRepository::NewL(0x2001844B)
# leaves KErrNotFound inside CAknTasHook::ConstructL (AknTasHook.cpp:270-280),
# which kills EIKSRVS: the AKNTASHOOK_ADDL macro (AknTasHook.h:66-73, used in
# AVKON ConstructL functions) does not trap, so the leave propagates through
# CEikServAppUi::ConstructL to RunServer's TRAP ("RunServer after TRAP
# error=-1", the LEAVETRACE-pinned r=013ec636 CAknTasHook::ConstructL+0x52
# pair).  The file is compiled from the genuine upstream definition
# uifw/AvKon/conf/s60/testability_2001844B.crml (keys 0x00000001/0x00000002,
# read always-pass, write restricted to the stub server SID 0x20019509) with
# both keys set to 0 -- KTasHookingOff, the state of a production device not
# running the test-automation server, which keeps the hook dormant.
CENREP_STAGE = [
    ("CENREP_10272618",
     PORT / "assets" / "cenrep" / "10272618.txt",
     "private/10202BE9/10272618.txt"),
    ("CENREP_2001844B (AVKON TAS hooking, from the genuine upstream CRML; both keys 0 = hooking off)",
     PORT / "assets" / "cenrep" / "2001844B.txt",
     "private/10202BE9/2001844B.txt"),
    ("CENREP_101F876E",
     PORT / "assets" / "cenrep" / "101F876E.txt",
     "private/10202BE9/101F876E.txt"),
    ("CENREP_102818E8",
     PORT / "assets" / "cenrep" / "102818E8.txt",
     "private/10202BE9/102818E8.txt"),
    ("CENREP_10272619",
     PORT / "assets" / "cenrep" / "10272619.txt",
     "private/10202BE9/10272619.txt"),
    # CENREP_101F8772: KCRUidCommonUi (genuine classicui CommonUi settings
    # repository, uidName KCRUidCommonUi uidValue 0x101F8772, owner 0x10207218;
    # classicui_plat/common_ui_settings_api/inc/CommonUiInternalCRKeys.h:22).
    # The file is compiled from the genuine upstream CRML
    # commonuis/CommonUi/conf/commonui_101F8772.crml (keys 0x1..0x5: int 0
    # automatic-highlight rw, read-only int min-digits, and three read-only
    # string keys, all reads always-pass) into the same UTF-16 text-repository
    # format as the entries above.  ph29a measured the port failing TEN
    # opens of this repository per boot: the file-server directory scan for
    # 101F8772.TXT in \\private\\10202be9\\ never matches (file absent), the
    # client CClientRepository::ConstructL leaves -1 ten times, and the last
    # one propagates unhandled into the EIKSRV error alert whose avkon note
    # layout then panics USER 18 (ETDes16MaxLengthNegative) in
    # CEikLabel::SetBufferReserveLengthL -- the phase-29 gate.
    ("CENREP_101F8772",
     PORT / "assets" / "cenrep" / "101F8772.txt",
     "private/10202BE9/101F8772.txt"),
]

# Genuine Feature Manager ROM feature file (\private\10205054\, FEATMGR_STAGE):
# passive data, but load-bearing for the Feature Manager server.  The genuine
# featmgrfeatureregistry.cpp:34-41 reads Z:\Private\10205054\feature* and
# PANICS FEATMGR-READFILE/EPanicNoFeatureFiles (KErrPathNotFound, measured
# ph17a: "Thread !FeatMgrServer Panic FEATMGR-READFILE 8") when the directory
# is absent -- ConstructL's ReadFeatureFilesL fail-closed path
# (featmgrserver.cpp:92-97).  The file is the genuine upstream sample the
# featuremgmt tools ship (featuremgr/tools/datfilehelpers/features.dat, 36
# bytes: header "feat"/version 1/flags 0, one supported feature
# uid 0x10000009 with data 0x99887766, one DSR uid 0x1000000a -- the "at
# least one DSR" the registry requires).  Staged verbatim, never edited: the
# server answers every FeatureSupported query from real data only.
FEATMGR_STAGE = [
    ("FEATMGR features.dat (genuine upstream featuremgmt tools sample)",
     PORT / "assets" / "featmgr" / "features.dat",
     "private/10205054/features.dat"),
]


# The typed launch chain, in dependency order (s60stage/README.md order;
# HSAPPLICATION.E32 is built but not in the manifest yet, so it is staged
# explicitly here).  AKNSKINSRVMAIN.EXE is deliberately absent: BCTESTPANE's
# rebuilt appui (BaseConstructL(0)) no longer connects to "!AknSkinServer",
# and the skin server itself dies with a #PF holding the console.
LAUNCH_STAGE = [
    ("CENTRALREPOSITORYSRV", GEN / "CENTRALREPOSITORYSRV.E32",
     "CENTRALREPOSITORYSRV.E32"),
    # ECOMSERVER is no longer typed: kGenuineBootList starts it before
    # FBSERV/WSERV now (the genuine SysStartup ordering), because WSERV's
    # plugin manager resolves its render-stage factories through
    # REComSession at construction time and cannot wait for a typed launch.
    # Still staged: the boot list reads C:\ECOMSERVER.E32 by FAT presence.
    # Typed at the prompt (not auto-launched): EIKSRVS.EXE is not in
    # kGenuineBootList, and real boot evidence shows it fails when
    # !CentralRepository is absent, so it is typed after
    # CENTRALREPOSITORYSRV.  Already staged by BOOT_STAGE; the de-dup in
    # build_staged keeps it staged exactly once.
    ("EIKSRVS", GEN / "EIKSRVS.EXE", "EIKSRVS.EXE"),
    ("APSEXE", GEN / "APSEXE.EXE", "APSEXE.EXE"),
    ("HSAPPLAUNCHER", GEN / "HSAPPLAUNCHER.E32", "HSAPPLAUNCHER.E32"),
    ("HSAPPLICATION", GEN / "HSAPPLICATION.E32", "HSAPPLICATION.E32"),
]

# Which members of the chain above are prerequisites of any AvKon app (the
# repository, ECOM, the Eikon app UI server, apparc) and which are homescreen
# applications that merely consume them.  A caller that only needs an AvKon app
# of its own on screen types the prerequisites -- four commands, none skipped
# (PREREQ_SKIPPED_LABELS is empty; AKNSKINSRVMAIN.EXE is not in LAUNCH_STAGE
# at all: BCTESTPANE's rebuilt appui calls BaseConstructL(0) instead of
# BaseConstructL(EAknEnableSkin), so nothing connects to "!AknSkinServer", and
# the skin server itself dies with a #PF holding the console).
PREREQ_LABELS = ("CENTRALREPOSITORYSRV", "EIKSRVS", "APSEXE")
HOMESCREEN_LABELS = ("HSAPPLAUNCHER", "HSAPPLICATION")
# A LAUNCH_STAGE member that is a prerequisite in principle but that the
# reduced chain must not type today: none.  AKNSKINSRVMAIN.EXE is not in
# LAUNCH_STAGE at all: BCTESTPANE's rebuilt appui calls BaseConstructL(0)
# instead of BaseConstructL(EAknEnableSkin), so AknsUtils::InitSkinSupportL is
# never reached and nothing connects to "!AknSkinServer", while the skin
# server itself dies with a #PF and, while dying, holds the console so the
# next typed command is never consumed.  Empty today, kept
# named so any future omission is stated here rather than silent.
PREREQ_SKIPPED_LABELS = ()


def launch_chain(include_homescreen=True):
    """[(label, FAT name)] to type at the prompt, in dependency order.

    include_homescreen=False keeps PREREQ_LABELS only, dropping the homescreen
    applications (HOMESCREEN_LABELS) and the skipped prerequisite
    (PREREQ_SKIPPED_LABELS); True keeps every LAUNCH_STAGE member.  Both sets
    are views of LAUNCH_STAGE, so a member can never be typed that the stage
    list does not describe.
    """
    drop = (set() if include_homescreen
            else set(HOMESCREEN_LABELS) | set(PREREQ_SKIPPED_LABELS))
    return [(label, name) for label, _, name in LAUNCH_STAGE
            if label.upper() not in drop]


def build_staged():
    """[(label, src, fat name)] actually staged, manifest + explicit, no dupes."""
    staged = {(str(Path(p).resolve()), name)
              for _, p, name in BOOT_STAGE + CORE_DLL_STAGE}
    out = list(BOOT_STAGE) + list(CORE_DLL_STAGE)

    def add(label, src, name):
        key = (str(Path(src).resolve()), name)
        if key in staged:
            return False
        staged.add(key)
        out.append((label, src, name))
        return True

    for label, src, name in list(_manifest_stage()) + list(LAUNCH_STAGE):
        add(label, src, name)

    # Passive data files from resources/ and graphics/ (data, not executables:
    # skipped by the import-closure pass below by their suffix).
    for label, src, name in RESOURCE_STAGE:
        add(label, src, name)

    # AppArc registration resources (\private\10003a3f\apps\, APPARC_REG_STAGE):
    # passive data, but load-bearing for the app list, so staged after the
    # resource pass where it can never be dropped.
    for label, src, name in APPARC_REG_STAGE:
        add(label, src, name)

    # Genuine Central Repository text repositories (\private\10202BE9\,
    # CENREP_STAGE): passive data, but load-bearing for every repository read
    # (EIKSRVS R_EIK_FEP_DEFAULT_DATA lookup first among them).
    for label, src, name in CENREP_STAGE:
        add(label, src, name)

    # Genuine Feature Manager ROM feature file (\private\10205054\,
    # FEATMGR_STAGE): load-bearing for the Feature Manager server's
    # ReadFeatureFilesL (the FEATMGR-READFILE panic without it).
    for label, src, name in FEATMGR_STAGE:
        add(label, src, name)

    # The WSERV standard render-stage plugin's sys/bin copy (STDPLUGIN_STAGE):
    # load-bearing for ECOM's plugin admission, staged after the resource pass
    # so it can never be dropped.
    for label, src, name in STDPLUGIN_STAGE:
        add(label, src, name)

    # Provider closure: stage every import-block provider that exists in
    # genuine/build even when the manifest omits it (today: AKNSKINSRV.DLL).
    # Transitive, bounded rounds; keys are the PE2 import block names.
    have_dlls = {Path(name).stem.upper() for _, _, name in out}
    gen_by_stem = {p.stem.upper(): p for p in GEN.iterdir() if p.is_file()}
    for _ in range(4):
        grew = False
        for _, src, name in list(out):
            if not str(src).upper().endswith((".E32", ".EXE", ".DLL")):
                continue
            for key, _count in import_blocks(src):
                if key.upper() in have_dlls:
                    continue
                cand = gen_by_stem.get(key.upper())
                if cand is not None and cand.suffix.upper() == ".DLL":
                    have_dlls.add(key.upper())
                    grew = add(key.upper(), cand, cand.name) or grew
        if not grew:
            break
    return out


def import_blocks(path):
    """[(key, slots)] of an image's PE2 import sections (header only)."""
    blob = Path(path).read_bytes()
    dll_refs, = struct.unpack_from("<i", blob, 84)
    imp_off, = struct.unpack_from("<I", blob, 108)
    blocks = []
    if imp_off and dll_refs:
        for i in range(dll_refs):
            name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * i)
            start = imp_off + name_off
            end = blob.index(b"\0", start)
            key = blob[start:end].decode("ascii", "replace").split(".")[0].split("{")[0]
            blocks.append((key, count))
    return blocks


def providers_without_image(src):
    """Import-block keys with no DLL image on this tree (header-derived
    forecast; the loader also truncates keys at 15 chars, so a longer stem
    can never resolve even when the DLL is staged)."""
    have = {p.stem.upper() for p in GEN.glob("*.DLL")}
    have.add("EUSER")
    return [(k, c) for k, c in import_blocks(src) if k.upper() not in have]


FAULT_KEYS = ("Exc ", "PanicKernExec", "FAULT:", "KERN 4", "KERN-4",
              "HEAP CORRUPTED", "Panic ")

rows = []   # (state, name, detail): True PASS / False FAIL / None BLOCKED


def row(name, ok, detail=""):
    rows.append((bool(ok), name, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))
    return ok


def blocked(name, detail):
    rows.append((None, name, detail))
    print(f"  [BLOCKED] {name}: {detail}")


def sh(*args, **kw):
    print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    return subprocess.run([str(a) for a in args], **kw)


def clean_env():
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "R1_FS_CHANNEL"):
        env.pop(k, None)
    return env


# --- disk staging (same geometry/QEMU shape as r1_genuine_gui_boot_test.py) --
def stage(staged):
    ok = True
    for label, src, name in staged:
        if not Path(src).exists():
            row(f"{label} source image present", False, f"missing {src}")
            ok = False
    if not row("kernel image present", KERNEL.exists(), str(KERNEL)):
        return False

    print(f"== building {DISK} ({DISK_MB} MB, {FS_SIZE >> 10} KiB FAT32 volume)")
    for p in (DISK, FSIMG):
        if p.exists():
            p.unlink()
    with open(DISK, "wb") as f:
        f.truncate(DISK_MB * 1024 * 1024)
    with open(FSIMG, "wb") as f:
        f.truncate(FS_SIZE)
    sh("mkfs.fat", "-F", "32", FSIMG, check=True)
    present = []
    made_dirs = set()
    for label, src, name in staged:
        if not Path(src).exists():
            continue
        parts = name.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d not in made_dirs:
                sh("mmd", "-i", FSIMG, f"::/{d}", check=True)
                made_dirs.add(d)
        sh("mcopy", "-i", FSIMG, src, f"::{name}", check=True)
        present.append((label, src, name))

    data = FSIMG.read_bytes()
    if len(data) > FS_SIZE:
        raise SystemExit("FAT image larger than partition")
    with open(DISK, "r+b") as f:
        f.seek(OFFSET_BYTES)
        f.write(data)
        entry = (bytes([0x80, 0x00, 0x02, 0x00, 0x0C, 0x00, 0x02, 0x00])
                 + PART_START_LBA.to_bytes(4, "little")
                 + PART_SECTORS.to_bytes(4, "little"))
        mbr = bytearray(512)
        mbr[446:462] = entry
        mbr[510], mbr[511] = 0x55, 0xAA
        f.seek(0)
        f.write(mbr)

    listing = sh("mdir", "-i", f"{DISK}@@{OFFSET_BYTES}", "-/", "::", check=True,
                 capture_output=True, text=True).stdout
    norm = "".join(listing.lower().split()).replace(".", "")
    missing = [name for _, _, name in present
               if name.rsplit("/", 1)[-1].lower().replace(".", "") not in norm]
    row("every staged image is listed on the FAT volume", not missing,
        f"{len(present)} files" if not missing else f"missing {missing}")
    return ok


# --- the boot + prompt driving ----------------------------------------------
def run_qemu(commands, gap, timeout):
    qemu = [
        "timeout", str(timeout), "qemu-system-i386",
        "-M", "q35", "-m", "128",
        "-netdev", "user,id=n0",
        "-device", "e1000,netdev=n0",
        "-audiodev", "none,id=a0",
        "-device", "AC97,audiodev=a0",
        "-vga", "std",
        "-display", "none", "-serial", "stdio",
        "-kernel", str(KERNEL),
        "-drive", f"file={DISK},format=raw,snapshot=on,if=none,id=d0",
        "-device", "ich9-ahci,id=sata",
        "-device", "ide-hd,drive=d0,bus=sata.0",
        "-monitor", "none", "-no-reboot",
    ]
    if LOG.exists():
        LOG.unlink()
    # Boot, then type each command at the prompt, one line each, `gap`
    # seconds apart; then keep the serial running for TAIL_WAIT.
    parts = [f"sleep {BOOT_WAIT}"]
    for name in commands:
        parts.append(f"printf '%s\\n' '{name}'")
        parts.append(f"sleep {gap}")
    parts.append(f"sleep {TAIL_WAIT}")
    feeder = "; ".join(parts)
    cmd = (f"{{ {feeder}; }} | "
           + " ".join(shlex.quote(a) for a in qemu)
           + f" > {shlex.quote(str(LOG))} 2>&1")
    print(f"== booting {KERNEL} (timeout {timeout}s) under "
          f"flock({LOCK.relative_to(REPO)})", flush=True)
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)   # serialise every QEMU run
        try:
            r = subprocess.run(["bash", "-c", cmd], env=clean_env(), check=False)
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    print(f"qemu wrapper exit {r.returncode} (124 == timeout killed it, expected)")
    return LOG.read_text(errors="replace") if LOG.exists() else ""


# --- log analysis ------------------------------------------------------------
def fault_lines(seg):
    return [ln.strip() for ln in seg.splitlines()
            if any(k in ln for k in FAULT_KEYS)]


def loader_complaints(seg):
    out = []
    for pat in (r"e32run: provider \S+ unavailable r=-?\d+",
                r"e32run: ordinal -?\d+ out of range \(have -?\d+\)",
                r"e32run: slot -?\d+ provider not resident",
                r"e32run: single-owner: \S+ uid3=\w+ (?:already running|claimed)",
                r"e32run: \S+: FatReadPath failed r=-?\d+",
                r"e32run: \S+: E32Validate failed r=-?\d+",
                r"e32run: \S+ needs a user heap but .* -> refused",
                r"e32run: \S+ needs the ring-3 bootstrap but .* -> refused",
                r"e32run: resident data arena full: .*",
                r"E32LoadDll: \S+ r=-?\d+"):
        out += [m.group(0) for m in re.finditer(pat, seg)]
    return out


def segment_for(text, name, cursor):
    """Log text between `cursor` and the shell's own verdict marker for
    `name` (or the rest of the log if the marker never came).

    Returns (pre, verdict, cursor_after_verdict).  `verdict` is the matched
    marker text, or None when no marker matched -- never the segment itself, so
    a caller cannot read "nothing was printed for this command" as a launch.
    """
    started = re.search(rf"{re.escape(name)} started \(user process, pid=\d+\)",
                        text[cursor:])
    notfound = re.search(rf"{re.escape(name)}: not found", text[cursor:])
    failed = re.search(rf"{re.escape(name)} \(([^)]*)\)", text[cursor:])
    hits = [(m.start(), m.end()) for m in (started, notfound, failed) if m]
    if not hits:
        return text[cursor:], None, None
    s, e = min(hits)
    return text[cursor:cursor + s], text[cursor + s:cursor + e], cursor + e


def report_launches(text, commands):
    print("\n== typed launch chain (in dependency order)")

    # Anchor: the boot chain must have reached the prompt before the typing.
    prompt_at = None
    for pat in (r"GenuineBoot: file server up, svcmgr fallback skipped",
                r"C:[/\\]>"):
        m = re.search(pat, text)
        if m:
            prompt_at = m.start()
            break
    row("boot chain reached the prompt before the first typed command",
        prompt_at is not None,
        "anchor found" if prompt_at is not None
        else "no boot-list completion / prompt marker in the log")

    cursor = prompt_at if prompt_at is not None else 0
    src_of = {name: src for _, src, name in LAUNCH_STAGE}
    for name in commands:
        pre, verdict, cursor2 = segment_for(text, name, cursor)
        seg = (pre or "") + (verdict or "")
        if cursor2 is not None:
            cursor = cursor2
        faults = fault_lines(seg)
        complains = loader_complaints(seg)
        if verdict and " started (user process, pid=" in verdict:
            row(f"{name} launched", True, verdict.strip())
        elif verdict and ": not found" in verdict:
            row(f"{name} launched", False,
                f"{verdict.strip()} -- FatReadPath did not find the FAT name")
        elif verdict:
            row(f"{name} launched", False, verdict.strip())
        else:
            blocked(f"{name} launched",
                    "no shell verdict marker; the shell/prompt was gone by "
                    "this command (see the segment tail below)")
        if (not verdict or " started (user process, pid=" not in verdict) \
                and name in src_of and Path(src_of[name]).exists():
            absent = providers_without_image(src_of[name])
            if absent:
                print(f"        header-derived, no DLL image on this tree: "
                      + ", ".join(f"{k}x{c}" for k, c in absent))
        for c in complains:
            print(f"        loader: {c}")
        for f in faults:
            print(f"        fault:  {f}")
    return cursor


def main():
    global DISK, FSIMG, LOG
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true",
                    help="print the staged set, typed commands and timing; no QEMU")
    ap.add_argument("--keep-disk", action="store_true",
                    help="reuse the staged disk image if it already exists")
    ap.add_argument("--gap", type=float, default=CMD_GAP,
                    help=f"seconds between typed commands (default {CMD_GAP})")
    ap.add_argument("--skip", action="append", metavar="LABEL",
                    help="never type this launch command; repeatable")
    ap.add_argument("--no-homescreen", action="store_true",
                    help="type only the AvKon prerequisite chain, omitting "
                         "HSAPPLAUNCHER.E32, HSAPPLICATION.E32 "
                         "(3 commands)")
    ap.add_argument("--log", help=f"serial log path (default: {LOG})")
    ap.add_argument("--tag", default="", help="suffix for the disk image names")
    args = ap.parse_args()

    if args.tag:
        DISK = OUTDIR / f"genuine_s60_launch_{args.tag}.img"
        FSIMG = OUTDIR / f"genuine_s60_launch_{args.tag}_fs.img"
    if args.log:
        LOG = Path(args.log)

    skip = {s.strip().upper() for s in (args.skip or ())}
    chain = launch_chain(not args.no_homescreen)
    commands = [name for label, name in chain
                if label.upper() not in skip and name.upper() not in skip]
    labels = dict(chain)
    omitted = [name for label, name in launch_chain(True) if name not in commands]
    staged = build_staged()

    print("== r1_genuine_s60_launch_test: genuine S60 launch chain at the prompt")
    print(f"kernel: {KERNEL}")
    print(f"log   : {LOG}")

    if args.dry_run:
        print(f"\n-- staged set ({len(staged)} files)")
        for label, src, name in staged:
            mark = "" if Path(src).exists() else "  [MISSING]"
            print(f"   {label:20s} -> \\{name}{mark}")
        print(f"\n-- typed at the prompt ({len(commands)} commands, "
              f"{args.gap}s apart, {BOOT_WAIT}s after boot)")
        for i, name in enumerate(commands, 1):
            print(f"   {i}. {labels.get(name, name):24s} (typed: {name})")
        if omitted:
            print(f"\n-- not typed ({len(omitted)}): " + ", ".join(omitted)
                  + ("  [--no-homescreen: AvKon prerequisites only]"
                     if args.no_homescreen else "  [--skip]"))
        total = BOOT_WAIT + len(commands) * args.gap + TAIL_WAIT
        print(f"\nfeeder timeline: sleep {BOOT_WAIT}; "
              + "; ".join(f"printf {c}; sleep {args.gap}"
                          for c in commands)
              + f"; sleep {TAIL_WAIT}  (~{total}s)")
        print("flock serialisation + clean_env would apply to a real run")
        print("\nRESULT: DRY-RUN (no QEMU)")
        return 0

    for tool in ("qemu-system-i386", "mkfs.fat", "mcopy", "mdir", "timeout"):
        if not shutil.which(tool):
            sys.exit(f"required tool missing: {tool}")

    if not (args.keep_disk and DISK.exists()):
        if not stage(staged):
            print("\nRESULT: FAIL (inputs missing)")
            return 1

    timeout = int(BOOT_WAIT + len(commands) * (args.gap + 2) + TAIL_WAIT + 15)
    text = run_qemu(commands, args.gap, timeout)
    if not text.strip():
        print("\nRESULT: FAIL (empty serial log)")
        return 1

    print("\n== boot chain anchors")
    for needle, label in (
            ("KERN spawning genuine boot DThread", "boot DThread spawned"),
            ("GenuineBoot: probing boot volume", "boot list probing the volume"),
            ("GenuineBoot: file server up, svcmgr fallback skipped",
             "boot list ran to completion"),
            ("ESHELL 0.01(4011)", "genuine ESHELL banner"),
            ("C:/>", "serial prompt")):
        row(label, needle in text, "")

    cursor = report_launches(text, commands)

    print("\n== faults (whole log)")
    faults = [ln for ln in text.splitlines() if any(k in ln for k in FAULT_KEYS)]
    row("no guest exception / panic / FAULT / KERN 4", not faults,
        "clean" if not faults else f"{len(faults)} line(s)")
    if faults:
        print("== fault excerpt")
        for ln in faults[:12]:
            print("   ", ln[:220])
    if cursor is not None:
        tail = text[cursor:].strip()
        if tail:
            print("== log tail after the last verdict (first 15 lines)")
            for ln in tail.splitlines()[:15]:
                print("   ", ln[:220])

    failed = [r for r in rows if r[0] is False]
    blocks = [r for r in rows if r[0] is None]
    passed = [r for r in rows if r[0] is True]
    print(f"\n{len(passed)} PASS, {len(failed)} FAIL, {len(blocks)} BLOCKED")
    for _, name, detail in blocks:
        print(f"  BLOCKED {name}")
        print(f"          {detail}")
    print(f"serial log: {LOG}")
    print("\nRESULT: " + ("FAIL" if failed else
                          "BLOCKED (untested: refusals, no faults)"
                          if blocks else "PASS"))
    # BLOCKED rows are legitimately untested (no shell verdict marker), so they
    # are not converted to FAIL -- but they are not success either: this
    # harness is a standalone honesty check, and exit 0 on an all-BLOCKED run
    # would green-light a boot where no launch image was ever consumed
    # (audit finding: BLOCKED was not FAIL at the old exit path).
    return 1 if (failed or blocks) else 0


if __name__ == "__main__":
    sys.exit(main())
