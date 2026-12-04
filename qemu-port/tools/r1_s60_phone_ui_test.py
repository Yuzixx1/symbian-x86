#!/usr/bin/env python3
"""r1_s60_phone_ui_test.py -- screenshot proof harness for the S60 phone UI.

This harness claims nothing about the S60 5th-edition phone UI -- status pane,
softkeys, app area -- by itself: it boots the port, types the genuine chain and
the genuine AvKon app, then reports the guest's own markers and the pixels it
captured.  What the run shows is bounded by the app it launches
(genuine/bctestpane/BCTESTPANE.E32, built by another workstream): if that app
does not draw an AvKon pane, the PNG shows exactly that, and the log rows say
which step it did not reach.

What a real run does:

1. Stages exactly what tools/r1_genuine_s60_launch_test.py stages -- boot list,
   core DLLs, every s60stage/manifest.json image, resources/ and graphics/
   data, provider closure -- by calling that harness's own
   ``build_staged()``, and appends the genuine app image
   ``genuine/bctestpane/BCTESTPANE.E32`` as the bare FAT name
   ``BCTESTPANE.E32`` at the volume root.  The app is typed by hand at the
   prompt, so no boot list and no manifest entry has to change for the proof.

   The same volume also receives the app's own data: the genuine default
   homescreen database
   ``upstream-symbian/oss.FCL.sf.app.homescreen/homescreenapp/hsapplication/
   resource/resource_emulator/homescreen.db``, copied byte for byte from that
   read-only upstream file (never generated here), staged as
   ``\\private\\20022f35\\homescreen.db`` -- the private directory the genuine
   main.cpp:204-212 probes first as ``c:/private/20022f35/homescreen.db``.
   C: is the one volume this port mounts (variant/qemu_variant_asic.cpp
   FatMount(4, 0), the ATA disk the genuine ELOCD stack also hands the file
   server), and the port has no ROM/Z: volume, so the app's
   ``z:/private/20022f35/homescreen.db`` fallback is deliberately left
   unstaged instead of being faked under a second drive letter.
2. Boots the port kernel headless with ``-vga std`` and a QMP socket, waits for
   the genuine ESHELL prompt ``C:/>``, then types the launch chain in
   dependency order -- three typed prerequisite members by default
   (CENTRALREPOSITORYSRV.E32, EIKSRVS.EXE, APSEXE.EXE; ECOMSERVER.E32 is
   started by the kernel boot list before FBSERV/WSERV, mirroring the genuine
   SysStartup ordering, because WSERV resolves its render-stage plugins
   through ECOM at construction time;
   ``--full-homescreen-chain`` types all six: also HSAPPLAUNCHER.E32 and
   HSAPPLICATION.E32) -- and finally ``BCTESTPANE.E32``.
   Each command is followed by a log-anchored wait on the kernel shell's own
   verdict line for that name, so the next command is typed only once the
   previous one has answered (a timeout is reported, never hidden).

   Scope reduction, stated as such: the two homescreen applications are
   consumers of this chain, not prerequisites of BCTESTPANE, and
   HSAPPLICATION.E32 page-faults inside its own database lookup (wild cr2 after
   the repository lookup answers -28), which killed the chain before the app
   below was ever typed.  AKNSKINSRVMAIN.EXE is not typed either: BCTESTPANE's
   rebuilt appui calls BaseConstructL(0) instead of
   BaseConstructL(EAknEnableSkin), so AknsUtils::InitSkinSupportL is never
   reached and nothing connects to ``!AknSkinServer``, while the skin server
   itself dies with a ``#PF`` and, while dying, holds the console so the next
   typed command is never consumed.
3. Waits for the app's own ``BCTESTPANE:`` RDebug markers, settles, types one
   last ``threads`` command at the guest shell to capture the hung EIKSRVS
   thread's state in the serial log, and takes a PNG screendump over QMP
   (``{"execute":"screendump", ..., "format":"png"}``, the sequence in
   tools/r1_genuine_retire_test.py:354-379) WHILE the app is alive.  The THREADS
   lines owned by EIKSRVS's shell-verdict pid are quoted info-only (no scoring);
   if the console is leased the command is not consumed, and that is reported
   rather than forced.  Apart from that single diagnostic command, the shell
   prompt is never typed at again, and the guest is
   never asked to switch the VGA mode back to text: this port has no real-mode
   int10 thunk (variant/kern_shell.cpp, "there is no real-mode int10 thunk to
   switch the hardware back to text"), and a text switch-back would capture the
   console instead of the app.  The shot is taken on the framebuffer as it
   stands, which is the only honest moment to look for a drawn phone UI.

Assertions (a real run):

  * genuine ESHELL banner and the serial prompt were reached;
  * every chain image produced the shell verdict ``started (user process,
    pid=N)`` AND the loader's own ``e32run: validate r=0`` and ``e32run: Loaded
    r=0`` inside that command's log segment -- i.e. launched with r=0;
  * the genuine app started, printed both of its AvKon markers, and was still
    alive at the moment of the screendump (no death marker before the shot);
  * the genuine database was staged from that upstream file and, once the
    app's own ``HS::main() call app.exec`` marker shows main() ran past the
    database branch, the genuine ``homescreen.db not in ROM!`` warning is
    absent -- i.e. the port's QFile::exists() substitute really did ask the
    file server and really did find the staged file.  Without that marker the
    warning's absence is reported as information, not asserted.  HSAPPLICATION
    is not typed in the default chain, so this branch is reported as staged
    input only unless ``--full-homescreen-chain`` is given;
  * no guest exception / panic / FAULT / ``#PF`` line in the log up to the
    shot (fault keys inherited from the S60 harness plus the page-fault
    vector; anything after the shot is printed as information only);
  * the QMP screendump produced a PNG, and that PNG is NOT blank: several
    distinct colours and no single colour covering essentially the whole
    frame.  The PNG path is printed for human inspection.

Deliberately NOT asserted: any fabricated quadrant art or hard-coded chrome
geometry.  The status pane / softkey / app-area pixels come from resident
genuine AVKON.DLL / EIKCORE.DLL code, so pinning their colours here would be
inventing evidence.  The non-blank check is a floor, not a UI claim: a solid
fill fails it, and so does the 2-colour VGA text console, but passing it only
means "something was drawn", not "this is the stock S60 phone UI".

Known limitation, reported rather than hidden: the shell only brings VBE up
lazily for names in its kGraphicsImage table (DESKTOP, GUISHELL, GUIFIXTURE,
DOOM, ...; variant/kern_shell.cpp:1377-1393).  BCTESTPANE is not in that
table, so unless the S60 chain (FBSERV/SCDV) has already programmed the
framebuffer, the dump is the std-VGA 720x400 TEXT console and the run fails
the non-blank row honestly, with the geometry printed.

--dry-run prints the staged set, the typed commands, the screendump path and
the assertion plan, and boots nothing: it creates no disk image, takes no lock
and starts no QEMU.  A real run takes flock(qemu-port/.sybian/qemu-slot.lock)
itself and holds it for the whole boot -- the S60 harness's run_qemu() is NOT
used, so the lock is taken exactly once -- and runs with LD_LIBRARY_PATH and
R1_FS_CHANNEL removed from the environment.

Usage (from qemu-port/):
  python3 tools/r1_s60_phone_ui_test.py --dry-run   # print the plan
  python3 tools/r1_s60_phone_ui_test.py             # boot, type, shoot, assert
Exit 0 = the chain launched cleanly and a non-blank framebuffer was captured;
1 = at least one FAIL.
"""
import argparse
import contextlib
import fcntl
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
KERNEL = PORT / "build" / "kernfull.elf"
LOCK = PORT / ".sybian" / "qemu-slot.lock"

# The genuine AvKon app: built by the bctestpane workstream, not by this
# harness.  Typed at the prompt as a bare FAT name, so it is in no manifest.
APP = PORT / "genuine" / "bctestpane" / "BCTESTPANE.E32"
APP_FAT_NAME = "BCTESTPANE.E32"
APP_MARKERS = (
    b"BCTESTPANE: app UI constructed (status pane + softkeys)",
    b"BCTESTPANE: status pane usual layout, softkeys installed",
)

# Genuine data the app expects, staged verbatim from the read-only upstream
# tree -- copied, never generated, never edited.  main.cpp:204-212 probes
# c:/private/20022f35/homescreen.db FIRST and only on a false answer falls back
# to the ROM copy at z:/private/20022f35/homescreen.db, so the genuine default
# database goes into the private directory the app names, on C: -- the one
# volume this port mounts (variant/qemu_variant_asic.cpp FatMount(4, 0), the
# same ATA disk the genuine ELOCD stack hands the file server).  The port has
# no ROM/Z: volume, so the app's z: fallback is left unstaged: staging it under
# a second letter would fabricate a drive the kernel does not have.
UP_HSAPP = (REPO / "upstream-symbian" / "oss.FCL.sf.app.homescreen" /
            "homescreenapp" / "hsapplication")
DATA_STAGE = [
    # The genuine app's own data: the homescreen database the app probes
    # FIRST (main.cpp:204-212, c:/private/20022f35/homescreen.db) ...
    ("HOMESCREEN.DB (genuine default DB)",
     UP_HSAPP / "resource" / "resource_emulator" / "homescreen.db",
     "private/20022f35/homescreen.db"),
    # ... and the app's AppArc registration resource, re-listed here so this
    # list alone stages a launchable volume: the S60 launch harness's
    # APPARC_REG_STAGE stages it too, and staged_set() de-duplicates on
    # (source, FAT name), so only one mcopy ever runs.
    ("BCTESTPANE_REG (AppArc registration resource)",
     PORT / "genuine" / "bctestpane" / "obj" / "bctestpane_reg.rsc",
     "private/10003a3f/apps/bctestpane_reg.rsc"),
    # The genuine AvKon ECOM plugin.  ECOM scans <drive>:\resource\plugins\*
    # (Discoverer.h:39) and pairs a registration rsc's base name with the DLL
    # of the same base name (EComEntryBase.cpp:58-75), so the registration
    # resource and the plugin DLL go to their genuine directories under those
    # names: resource/plugins/akninit.rsc + sys/bin/akninit.dll.
    ("AKNINIT.RSC (genuine AvKon ECOM registration)",
     PORT / "genuine" / "build" / "AKNINIT.RSC",
     "resource/plugins/akninit.rsc"),
    ("AKNINIT.DLL (genuine AvKon ECOM plugin, UID3 0x100056C8)",
     PORT / "genuine" / "build" / "AKNINIT.DLL",
     "sys/bin/akninit.dll"),
    # A second copy at the FAT volume ROOT: genuine EFILE \\sys\\bin protection
    # denies RLibrary::GetInfo("C:\sys\bin\akninit.dll"), and ECOM's fallback
    # (log ECOMRES: GetInfo fallback len=12) then probes C:\akninit.dll /
    # \akninit.dll; without a root copy ValidateRegistryL purges the plugin.
    # staged_set() de-duplicates on (source, FAT name); the names differ, so
    # both copies are kept, on purpose -- the same dual staging EIKSRVUI.DLL
    # already relies on.
    ("AKNINIT.DLL at the FAT root (ECOM GetInfo fallback)",
     PORT / "genuine" / "build" / "AKNINIT.DLL",
     "akninit.dll"),
    # EiksrvUi already sits at the FAT root (the shared harness stages it
    # there); the genuine eiksrv.cpp:163-172 opens <drive>:\sys\bin\EiksrvUi.dll,
    # so a second copy is staged at that genuine path.  staged_set()
    # de-duplicates on (source, FAT name); the paths differ, so both copies
    # are kept and both mcopies run, on purpose.
    ("EiksrvUi.dll at the genuine sys/bin path (eiksrv.cpp:163-172)",
     PORT / "genuine" / "build" / "EIKSRVUI.DLL",
     "sys/bin/eiksrvui.dll"),
    # The genuine CEikCoCtlLibrary resource file: LafEnv::CoctlResourceFile()
    # (upstream uiklaf/src/lafenv.cpp:632) answers
    # z:\System\Data\eikcoctl.rsc, and the stage audit found that file absent
    # from the FAT volume.  Built from the unmodified upstream source by
    # genuine/eikcoctl/build_eikcoctl_rsc.py; staged at the genuine path on
    # the one volume this port mounts.
    ("EIKCOCTL.RSC (genuine CoCtl resource, LafEnv::CoctlResourceFile)",
     PORT / "genuine" / "build" / "EIKCOCTL.RSC",
     "SYSTEM/DATA/EIKCOCTL.RSC"),
    # The genuine AvKon private resource file: CAknLibrary::ResourceFileArrayL
    # (upstream uifw/AvKon/src/aknlib.cpp:60) opens z:\resource\aknpriv.rsc
    # (KAknPrivResourceFile), and the stage audit found that file absent from
    # the FAT volume.  Built from the unmodified upstream source by
    # genuine/avkon/build_aknpriv_rsc.py; staged at the genuine path on the
    # one volume this port mounts.
    ("AKNPRIV.RSC (genuine AvKon private resource, aknlib.cpp:60)",
     PORT / "genuine" / "build" / "AKNPRIV.RSC",
     "resource/aknpriv.rsc"),
    # The resource files CEikonEnv::LoadLibrariesL adds through the AKNINIT
    # plugin's CAknDllInitializer::ResourceFileArrayL (upstream
    # uifw/AvKon/initsrc/akninit.cpp:95-151): the genuine names are ROM paths
    # (EIKCOLIB.CPP:243 z:\resource\eikcoctl.rsc, aknlib.cpp:44/48
    # z:\resource\avkon.rsc / aknpriv.rsc, eikctl/src/EIKCTLIB.CPP:62
    # z:\resource\eikctl.rsc, cdlgsrc/EIKCDLIB.CPP:78
    # z:\resource\eikcdlg.rsc), and the port's Z: is deliberately unmounted
    # (efile_glue.cpp:364-378).  CCoeEnv::AddResourceFileL redirects a Z:
    # name to the same path on C: (genuine/uikon/inc/COEMAIN.CPP,
    # AddResourceFileL port bridge).  The s60 launch harness already stages
    # avkon.rsc / eikctl.rsc / eikcdlg.rsc from qemu-port/resources/ and this
    # list stages AKNPRIV.RSC above; the one file the stage audit found
    # absent from every path was eikcoctl.rsc, staged here (the same
    # genuine/build EIKCOCTL.RSC image the LafEnv path above stages).
    ("EIKCOCTL.RSC at the genuine resource path (CEikCoCtlLibrary::ResourceFile, EIKCOLIB.CPP:243)",
     PORT / "genuine" / "build" / "EIKCOCTL.RSC",
     "resource/eikcoctl.rsc"),
    # EIKCDLG.RSC is the one resource name above the launch harness never
    # stages: it exists as a genuine rcomp output (qemu-port/resources/
    # eikcdlg.rsc, byte-identical to genuine/eikdlg/obj/eikcdlg.rsc) but the
    # resources/manifest.json has no eikcdlg key, and _resource_stage()
    # derives from that manifest.  Without it the fifth plugin add
    # (CEikCDlgLibrary::ResourceFile) leaves KErrNotFound at the C:\resource
    # directory scan (the run's [MTCHDIAG] gen="EIKCDLG RSC" walk answers no
    # match) and EIKSRVS dies KErrNotFound.
    ("EIKCDLG.RSC (genuine EikCDlg resource, CEikCDlgLibrary::ResourceFile, EIKCDLIB.CPP:78)",
     PORT / "resources" / "eikcdlg.rsc",
     "resource/eikcdlg.rsc"),
    # The genuine default S60 skin, 101f84b9.  docs/ROM_DUMP_5800_NOTES.md:14
    # records that the 5800 RPKG carries skins under resource/skins/101f84b9/
    # (.sel, Series60Skin.mbm, Series60Skin.mif), and :18 that all three are
    # byte-identical to the X6-00 device copy in
    # "Extractions from X6-00/skins/101f84b9/".  Copied byte-for-byte into
    # assets/skins/101f84b9/ (never generated, never edited) and staged at the
    # genuine FAT path on the one volume this port mounts, as C:.
    ("101f84b9.sel (genuine default S60 skin descriptor)",
     PORT / "assets" / "skins" / "101f84b9" / "101f84b9.sel",
     "resource/skins/101f84b9/101f84b9.sel"),
    ("Series60Skin.mbm (genuine default S60 skin bitmaps)",
     PORT / "assets" / "skins" / "101f84b9" / "Series60Skin.mbm",
     "resource/skins/101f84b9/Series60Skin.mbm"),
    ("Series60Skin.mif (genuine default S60 skin icons)",
     PORT / "assets" / "skins" / "101f84b9" / "Series60Skin.mif",
     "resource/skins/101f84b9/Series60Skin.mif"),
    # The genuine AVKON bitmap file EIKSRVS's own cursor step reads:
    # CEikServAppUi::LoadBitmapCursorsL (EIKSRVUI.CPP:1427) opens the
    # r_akn_custom_text_cursors resource, whose bmpFile is AVKON_BITMAP_FILE
    # = "z:\resource\apps\avkon2.mbm" (avkon.hrh:1689), resolved by the port's
    # Z:->C: bridge against C:\resource\apps\avkon2.mbm.  Byte-identical copy
    # of the 5800 RPKG file Z:\resource\apps\avkon2.mbm
    # (tools/rom_extract.py --extract SYM.RPKG, assets/apps/avkon2.mbm, MD5
    # 0008b7ea76ffad0fb86929eaf1fc7736; MBM UID1 0x10000037 UID2 0x10000042).
    # Without it the AknIconUtils::CreateIconL step of LoadBitmapCursorsL
    # leaves KErrNotFound and kills EIKSRVS the same way the missing TAS
    # repository did (inference from EIKSRVUI.CPP:1427-1480 source, pinned
    # by the LEAVETRACE diagnostics).
    ("avkon2.mbm (genuine AVKON bitmap file, EIKSRVS cursor step)",
     PORT / "assets" / "apps" / "avkon2.mbm",
     "resource/apps/avkon2.mbm"),
    # The clock anim DLL CEikonEnv::ConstructL's FINAL step loads: InitInfoMsgL
    # -> CEikMsgWin::ConstructL (eikmsg.CPP:100) -> CEikonEnv::ClockDllL
    # (EIKENV.CPP:1680) -> RAnimDll::Load(LafEnv::ClockDllName() =
    # "z:\\system\\libs\\clocka.dll", uiklaf/src/lafenv.cpp:895-902), which
    # leaves with the loader error when the file is absent -- the measured
    # cdlecore1 blocker (User::Leave(-1) at CEikonEnv::ClockDllL()+0x5d,
    # LEAVETRACE-symboled), killing EIKSRVS before !EikAppUiServer.
    # The genuine 5800 ROM copy (SYM.ROM Sys\Bin\ClockA.dll) is an ARM image
    # and no upstream clone carries CLOCKA's source, so this is the minimal
    # x86 shim built by genuine/clocka/build_clocka.py against the genuine
    # WSERV contract (CWsAnimDll::LoadL, ANIMDLL.CPP:853-876): uid2
    # KWservAnimDllUid 0x10003B22, uid3 0x10000196 (both read off the ROM
    # image), ordinal 1 = CreateCAnimDllL returning a CAnimDll whose
    # CreateInstanceL leaves KErrNotSupported.  On this port no instance is
    # ever requested: RMessageWindow, the clock DLL's only client in this
    # chain, is a link stub (genuine/uikon/imports/inc/messagewindow.h).
    # FAT destination spelled SYSTEM/LIBS (not system/libs) to match the
    # directory-case the volume already carries (SYSTEM/DATA/EIKCOCTL.RSC):
    # mmd would otherwise prompt on the case-clashing long name, and FAT is
    # case-insensitive at lookup.
    ("CLOCKA.DLL (clock anim DLL shim, CEikonEnv::ClockDllL)",
     PORT / "genuine" / "build" / "CLOCKA.DLL",
     "SYSTEM/LIBS/CLOCKA.DLL"),
    # A second copy at the FAT volume ROOT: the port's in-kernel !Loader shim
    # resolves a library name by trying it as given, then drive-less, then
    # the volume-root basename form "\\CLOCKA.DLL" (variant/e32load.cpp
    # ELoadLibrary candidate chain), and the measured clockfix1 boot shows
    # every candidate miss the SYSTEM\\LIBS path (FatReadPath r=-1 x3).  The
    # same dual staging EIKSRVUI.DLL and AKNINIT.DLL already rely on;
    # staged_set() dedupes on (source, FAT name) so both copies are kept.
    ("CLOCKA.DLL at the FAT root (loader basename candidate)",
     PORT / "genuine" / "build" / "CLOCKA.DLL",
     "CLOCKA.DLL"),
    # PHASE-24: the AVKON key-sound anim DLL.  CEikServAppUi::ConstructL's
    # key-sound step (genuine EIKSRVUI.CPP:1059) loads "AknAnimDll.Dll" into
    # WSERV; the ph24b boot measured every loader candidate missing
    # (`LOADER-SHIM: ELoadLibrary \AknAnimDll.Dll r=-1`), the unchecked Load
    # return then fed RAnim::Construct an unbound handle and WSERV killed
    # EIKSRVS::EikAppUiServerThread with WSERV 3 (EWservPanicHandle,
    # w32cmd.h:2049) before !EikAppUiServer published.  The genuine
    # AknAnimDll (uifw/AvKon/animdllsrc, mmp UID 0x10003B22 0x100056E0)
    # links HWRMLightClient/tactileclickplugin, which this port does not
    # carry, so this is the minimal x86 shim built by
    # genuine/aknanim/build_aknanim.py against the same genuine WSERV
    # contract as CLOCKA (uid2 KWservAnimDllUid, ordinal 1 =
    # CreateCAnimDllL), answering the EAnimKeySound instance request with a
    # no-op CWindowAnim.  Same dual root + SYSTEM/LIBS staging as CLOCKA.
    ("AknAnimDll.DLL at the FAT root (loader basename candidate)",
     PORT / "genuine" / "build" / "AKNANIM.DLL",
     "AknAnimDll.DLL"),
    ("AknAnimDll.DLL (avkon key-sound anim DLL shim, CEikServAppUi keysound step)",
     PORT / "genuine" / "build" / "AKNANIM.DLL",
     "SYSTEM/LIBS/AknAnimDll.DLL"),
    # B1 (font gate, FONT_PROVISIONING_ANALYSIS.md section 5): the one
    # in-tree .gdr bitmap font (upstream referencefonts, name strings
    # Eiko/Calcin/Digita/Symbo), staged where CFontStore::LoadFontsAtStartupL
    # looks (FNTSTORE.CPP:4599 KFBSERVFontDirSecure = y:\\resource\\fonts\\,
    # probed on this port as \\resource\\fonts\\* with r=-12 while empty).
    # Decisive cheap probe: does the FNTSTR .gdr path work at all (the two
    # READMEs contradict each other -- genuine/fonts/fntstr/README.md:26-31
    # says FNTSTR's ESTOR is genuine, genuine/fbs/README.md:71-73 says the
    # .gdr path answers KErrNotSupported).  Copied byte for byte from the
    # read-only upstream tree; never generated, never edited.
    ("EON14.GDR (genuine in-tree bitmap font, \\resource\\fonts probe)",
     REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc" /
     "fontservices" / "referencefonts" / "bitmap" / "fntfiles" / "eon14.gdr",
     "resource/fonts/eon14.gdr"),
    # A (font gate, FONT_PROVISIONING_ANALYSIS.md section 5 option A): the
    # genuine FreeType rasterizer plugin.  FBSERV's REComSession calls are
    # bound to the genuine ECOM.DLL provider now (genuine/fbs
    # PROVIDER_DEFS ecom; the imports/ecom_stub.cpp link stub is retired),
    # so CFbTop::LoadOpenFontLibraries can enumerate
    # KUidOpenFontRasterizerPlunginInterface.  ECOM scans
    # <drive>:\resource\plugins\* and pairs each registration .rsc with a
    # DLL by base name (RegistryData_port.cpp:1986-1988), so the genuine
    # registration resource (compiled from the unmodified upstream
    # freetypefontrasteriser/src/freetype.rss by
    # genuine/fonts/freetype/build_freetype_rsc.py: dll_uid 0x100012A7,
    # interface 0x101F7F5D, implementation 0x101F7F5E) is staged as
    # freetype.rsc and the plugin DLL (genuine/build/FREETYPE.DLL, UID3
    # 0x100012A7) as freetype.dll -- same dual staging (sys\bin + volume
    # root) AKNINIT.DLL relies on, because EFILE's \sys\bin protection
    # denies RLibrary::GetInfo("C:\sys\bin\...") and ECOM's fallback then
    # probes C:\freetype.dll / \freetype.dll.
    ("FREETYPE.RSC (genuine FreeType ECOM registration)",
     PORT / "genuine" / "build" / "FREETYPE.RSC",
     "resource/plugins/freetype.rsc"),
    ("freetype.dll at the genuine sys/bin path (ECOM plugin DLL, UID3 0x100012A7)",
     PORT / "genuine" / "build" / "FREETYPE.DLL",
     "sys/bin/freetype.dll"),
    # NO root copy here: s60stage/manifest.json already stages FREETYPE.DLL
    # at the volume root (its "FREETYPE" entry), which serves ECOM's
    # RLibrary::GetInfo fallback.  A second ::freetype.dll would make
    # mcopy prompt on the existing FREETYPE.DLL with no stdin to answer,
    # hanging the whole stage pass.
    # B2 (font gate, FONT_PROVISIONING_ANALYSIS.md section 5): the X6-00
    # ROM TTFs from assets/fonts/nokia/ (read-only copies, never edited),
    # staged where CFontStore::LoadFontsAtStartupL enumerates
    # (FNTSTORE.CPP:4599, \resource\fonts\*).  Their OpenType name tables
    # declare exactly the families the genuine AknFontProvider product
    # table asks for: s60snr.ttf/s60ssb.ttf = "Series 60 Sans",
    # s60tsb.ttf = "Series 60 Sans TitleSmBd", S60ZDIGI.ttf =
    # "Series 60 ZDigi".  The .ttf load path needs no store streams:
    # SanityCheckFontFileL reads via RFile and LoadFileAsOpenFontL goes
    # through the rasterizer (FNTSTORE.CPP:2454-2526, 2583-2630), so the
    # GDI-local ESTOR stubs (ph20a's -5 on the .gdr) do not block it.
    ("s60snr.ttf (Series 60 Sans Regular, \\resource\\fonts)",
     PORT / "assets" / "fonts" / "nokia" / "s60snr.ttf",
     "resource/fonts/s60snr.ttf"),
    ("s60ssb.ttf (Series 60 Sans SemiBold, \\resource\\fonts)",
     PORT / "assets" / "fonts" / "nokia" / "s60ssb.ttf",
     "resource/fonts/s60ssb.ttf"),
    ("s60tsb.ttf (Series 60 Sans TitleSmBd, \\resource\\fonts)",
     PORT / "assets" / "fonts" / "nokia" / "s60tsb.ttf",
     "resource/fonts/s60tsb.ttf"),
    ("S60ZDIGI.ttf (Series 60 ZDigi, \\resource\\fonts)",
     PORT / "assets" / "fonts" / "nokia" / "S60ZDIGI.ttf",
     "resource/fonts/S60ZDIGI.ttf"),
]

# Emitted by the genuine main.cpp:210 through qWarning()/RDebug when
# QFile::exists() answered false for BOTH the c: file and the z: copy.
ROM_DB_WARNING = "homescreen.db not in ROM!"
# The app's own marker *after* copyHsDatabaseFileFromRom() returns
# (main.cpp:158): its presence proves the database branch really ran, so the
# warning's absence is evidence and not a gap.
MAIN_RAN_PAST_DB = "HS::main() call app.exec"

# Staging, boot list, core DLLs, manifest and provider-closure passes and the
# typed chain are owned by the S60 launch harness; reuse them so this harness
# can never drift from the documented chain.
sys.path.insert(0, str(HERE))
import r1_genuine_s60_launch_test as s60  # noqa: E402

OUTDIR = Path("/tmp/opencode")
DISK = OUTDIR / "s60_phone_ui.img"
FSIMG = OUTDIR / "s60_phone_ui_fs.img"
LOG = OUTDIR / "s60_phone_ui.log"
PNG = OUTDIR / "s60_phone_ui.png"
SOCK = OUTDIR / "s60_phone_ui.qmp.sock"

DISK_MB = 128
PART_START_LBA = 2048
PART_SECTORS = 196608
FS_SIZE = PART_SECTORS * 512
OFFSET_BYTES = PART_START_LBA * 512

PROMPT = b"C:/>"
PROMPT_WAIT = 180.0     # boot chain -> ESHELL prompt (VBE boot is slower)
CMD_WAIT = 60.0         # typed chain command -> the shell's verdict line
APP_WAIT = 120.0        # typed app -> its AvKon markers
# The genuine chain (CENTRALREPOSITORYSRV typed, ECOMSERVER started by the
# boot list, EIKSRVS + APSEXE typed, then BCTESTPANE) needs headroom over the old 150/45/90
# caps, but 300/120/180 burned >5.5 min per dead-early boot; 180/60/120
# keeps that headroom while halving the failure latency.
SHOT_SETTLE = 2.0       # let AVKON draw the pane chrome after the last marker
# One last shell command just before the shot: its serial output records the
# state of the hung EIKSRVS thread.  The anchor is kern_shell.cpp's
# KPrintf("%d threads:\r\n", n); if the console is leased the command is never
# consumed, which is reported rather than forced.
THREADS_WAIT = 5.0
THREADS_ANCHOR = b"threads:"

# Non-blank floor.  A solid fill (one colour) and the two-colour VGA text
# console both fail; anything actually drawn clears it.
MIN_DISTINCT = 4
MAX_DOMINANT_SHARE = 0.995
MIN_W, MIN_H = 320, 200

# Anything the app must not print between its start and the screendump.
DEATH_MARKERS = ("console lease released (owner died)", "reaped ")

# Fault keys: the S60 harness's set (Exc / PanicKernExec / FAULT: / KERN 4 /
# HEAP CORRUPTED / Panic) plus the page-fault vector this task names.
FAULT_KEYS = s60.FAULT_KEYS + ("#PF", "PageFault", "panic pid=", "PANIC pid=")

# EIKSRVS.EXE is a typed chain member now (s60.launch_chain(False) yields it
# after CENTRALREPOSITORYSRV.E32 and before APSEXE.EXE): it is not in
# kGenuineBootList because real boot evidence shows it fails when
# !CentralRepository is absent, so its start signature is the
# shell's own verdict for a typed image ("EIKSRVS.EXE started (user process,
# pid=N" plus the loader's "e32run: validate r=0" / "e32run: Loaded r=0"), the
# same as every other chain member -- the "GenuineBoot: EIKSRVS.EXE r=..."
# line went away with the boot-list launch itself.
EIKSRVS_FAT_NAME = "EIKSRVS.EXE"
# CEikServAppUiServer is CServer2-derived (genuine eiksrv.cpp:99
# StartL(EIKAPPUI_SERVER_NAME)) and publishes through the same exec127 path
# every server in this port takes; the trace wrapper prints it (real log:
# "exec127 ServerCreateWithOptions: r=2094399488 pid=9 name=<!FileServer>
# thr=10" -- success is a positive handle, not r=0).  The pre-EIKSRVS log
# shows the client-side miss these rows must not see again: "exec128
# SessionCreate: r=-1 pid=29 name=<!EikAppUiServer> thr=30".
EIKAPPUI_SERVER = "!EikAppUiServer"
SERVER_PUBLISH_PREFIX = "ServerCreateWithOptions: r="
SESSION_MISS_PREFIX = "SessionCreate: r=-"
# Where the boot window starts: the boot list announces itself before its
# first launch (real log: "GenuineBoot: probing boot volume for the genuine
# startup chain").
BOOT_WINDOW_ANCHOR = "GenuineBoot: probing boot volume"

# Additive diagnosis of the typed EIKSRVS.EXE: last N pre-shot guest log lines
# tied to its shell-verdict pid.  These are printed with info() only -- they
# never enter `rows`, so PASS/FAIL scoring and the screenshot logic are
# untouched.  Signatures are quoted from real logs/sources: exec127/exec128
# carry "pid=N" (variant/e32load.cpp:3403), [CENREPTRACE] carries the FEP
# repository UID as arg0 (genuine/centralrepo/patched/srvsess.cpp:189), and
# [EIKSRVTRACE] is the genuine eiksrv.cpp marker.
EIKSRV_TRACE_TAGS = ("[EIKSRVTRACE]", "[CENREPTRACE]")
FEP_REPO_UID = "0x10272618"
EXEC_TAGS = ("exec127", "exec128", "SENDDIAG")
TAIL_LINES = 10

rows = []   # (ok, name, detail)


def row(name, ok, detail=""):
    rows.append((bool(ok), name, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}"
          + (f": {detail}" if detail else ""))
    return ok


def info(name, detail=""):
    print(f"  [INFO] {name}" + (f": {detail}" if detail else ""))


def sh(*args, **kw):
    print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    return subprocess.run([str(a) for a in args], **kw)


def clean_env():
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "R1_FS_CHANNEL"):
        env.pop(k, None)
    return env


def clean_process_env():
    """Apply clean_env()'s removals to this process too.

    The pixel check imports Pillow into this process, and an inherited
    LD_LIBRARY_PATH can make that import fail against a stray libstdc++
    (observed: "GLIBCXX_3.4.30 not found" from PIL/_imaging).  QEMU already
    runs with those variables removed; the analysis half must match.
    """
    for k in ("LD_LIBRARY_PATH", "R1_FS_CHANNEL"):
        os.environ.pop(k, None)


# --- staged set --------------------------------------------------------------
# What this gate types: the four members s60.launch_chain(False) yields -- the
# prerequisites only.  The homescreen applications
# (s60.HOMESCREEN_LABELS: HSAPPLAUNCHER.E32, HSAPPLICATION.E32) consume that
# chain rather than precede anything BCTESTPANE needs, and HSAPPLICATION
# page-faults inside its own database lookup today (wild cr2 after the
# repository lookup answers -28), killing the chain before BCTESTPANE.E32 is
# typed.  AKNSKINSRVMAIN.EXE is not typed either: BCTESTPANE's rebuilt appui
# calls BaseConstructL(0), so nothing connects to "!AknSkinServer", and the
# skin server itself dies with a #PF holding the console.
AVKON_PREREQ_ONLY = True


def chain_commands(include_homescreen=not AVKON_PREREQ_ONLY):
    """The chain this gate types, in the S60 harness's own dependency order."""
    return [name for _, name in s60.launch_chain(include_homescreen)]


def chain_omitted(commands):
    """Chain members this run deliberately does not type."""
    return [name for _, name in s60.launch_chain(True) if name not in commands]


def staged_set():
    """s60 manifest/boot/data staging + the genuine DB + the genuine app.

    De-duplicates by FAT name, keeping the first occurrence: s60.build_staged()
    already stages BCTESTPANE.E32 via s60stage/manifest.json, so the genuine
    app must not be appended again -- the second ``mcopy ::BCTESTPANE.E32``
    exits 1 and staging aborts before QEMU.  When the genuine app is not built
    yet (and hence absent from the manifest pass), it is still appended so a
    real run fails loudly and a dry-run marks it [MISSING].

    DATA_STAGE is appended unconditionally: the genuine database is the app's
    own input, not an executable, and a run without it would test the app's
    ROM-fallback path instead of the volume the port actually mounts.
    """
    staged = []
    seen = set()
    for label, src, name in s60.build_staged():
        key = (str(Path(src).resolve()), name)
        if key in seen:
            continue
        seen.add(key)
        staged.append((label, src, name))
    for label, src, name in DATA_STAGE:
        key = (str(Path(src).resolve()), name)
        if key in seen:
            continue
        seen.add(key)
        staged.append((label, src, name))
    if not any(name.upper() == APP_FAT_NAME.upper()
               for _, name in seen):
        staged.append(("BCTESTPANE (genuine AvKon app, typed at the prompt)",
                       APP, APP_FAT_NAME))
    return staged


def stage_disk(staged):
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
    present, made = [], set()
    for label, src, name in staged:
        if not Path(src).exists():
            continue
        parts = name.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d not in made:
                sh("mmd", "-i", FSIMG, f"::/{d}", check=True)
                made.add(d)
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

    listing = sh("mdir", "-i", f"{DISK}@@{OFFSET_BYTES}", "-/", "::",
                 capture_output=True, text=True, check=True).stdout
    norm = "".join(listing.lower().split()).replace(".", "")
    missing = [name for _, _, name in present
               if name.rsplit("/", 1)[-1].lower().replace(".", "") not in norm]
    row("every staged image is listed on the FAT volume", not missing,
        f"{len(present)} files" if not missing else f"missing {missing}")
    return ok and not missing


# --- QMP screendump (tools/r1_genuine_retire_test.py:354-379 pattern) --------
def qmp_screendump(sock_path, png):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and not sock_path.exists():
        time.sleep(0.2)
    if not sock_path.exists():
        return False
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5)
        s.connect(str(sock_path))
        f = s.makefile("rwb")
        f.readline()                                   # QMP greeting
        f.write(b'{"execute":"qmp_capabilities"}\n')
        f.flush()
        f.readline()
        if png.exists():
            png.unlink()
        f.write((f'{{"execute":"screendump","arguments":{{"filename":"{png}",'
                 f'"format":"png"}}}}\n').encode())
        f.flush()
        for _ in range(10):
            line = f.readline()
            if not line or b"return" in line or b"error" in line.lower():
                break
        f.close()
        s.close()
    except OSError as exc:
        print(f"  [WARN] QMP screendump failed: {exc}")
        return False
    for _ in range(20):
        if png.exists() and png.stat().st_size > 1000:
            return True
        time.sleep(0.15)
    return png.exists() and png.stat().st_size > 1000


# --- non-blank framebuffer check (a floor, not a UI claim) -------------------
def check_nonblank(png):
    """Several distinct colours and no single colour filling the frame."""
    try:
        from PIL import Image
    except Exception as exc:
        return False, f"PIL unavailable: {exc}", []
    try:
        im = Image.open(png).convert("RGB")
    except Exception as exc:
        return False, f"cannot open {png}: {exc}", []
    w, h = im.size
    if w < MIN_W or h < MIN_H:
        return False, f"image {w}x{h} is smaller than {MIN_W}x{MIN_H}", []
    colours = im.getcolors(maxcolors=1 << 21)
    if colours is None:
        return False, f"colour histogram overflow on {w}x{h}", []
    colours.sort(key=lambda c: c[0], reverse=True)
    total = float(w * h)
    distinct = len(colours)
    dominant_share = colours[0][0] / total
    top = [(tuple(rgb), count, count / total) for count, rgb in colours[:5]]
    detail = (f"{w}x{h}, {distinct} distinct colours, largest {top[0][0]} "
              f"covers {dominant_share:.1%}; top: "
              + ", ".join(f"{rgb}x{count} ({share:.1%})"
                          for rgb, count, share in top))
    if (w, h) == (720, 400):
        detail += ("  (720x400 is the std-VGA TEXT console shape: a "
                   "graphics-mode capture is normally the LFB)")
    ok = distinct >= MIN_DISTINCT and dominant_share <= MAX_DOMINANT_SHARE
    return ok, detail, top


# --- boot, type the chain + the app, shoot while it is alive -----------------
def qemu_argv():
    return [
        "qemu-system-i386", "-M", "q35", "-m", "128",
        "-netdev", "user,id=n0", "-device", "e1000,netdev=n0",
        "-audiodev", "none,id=a0", "-device", "AC97,audiodev=a0",
        "-vga", "std",
        "-display", "none", "-serial", "stdio",
        "-kernel", str(KERNEL),
        "-drive", f"file={DISK},format=raw,snapshot=on,if=none,id=d0",
        "-device", "ich9-ahci,id=sata",
        "-device", "ide-hd,drive=d0,bus=sata.0",
        "-qmp", f"unix:{SOCK},server,nowait",
        "-monitor", "none", "-no-reboot",
    ]


def wait_for_any(path, needles, pos, timeout):
    """(pos_after_match, needle) for the first of `needles` at/after `pos`."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            window = path.read_bytes()[pos:]
        except OSError:
            window = b""
        hits = [(i, n) for i, n in ((window.find(n), n) for n in needles)
                if i >= 0]
        if hits:
            i, n = min(hits)
            return pos + i + len(n), n
        if time.monotonic() >= deadline:
            return None, None
        time.sleep(0.15)


def verdict_needles(name):
    """The kernel shell's own verdict lines for a typed image (kern_shell.cpp
    RunImage): started / not found / (<errname>)."""
    raw = name.encode()
    return (raw + b" started (user process, pid=",
            raw + b": not found",
            raw + b" (")


def boot_and_drive(commands):
    """Boot, type the chain, type the app, screendump while it is alive.

    Returns (shot, pos_at_shot, typed, notes), `typed` being the chain commands
    actually written to the serial prompt.  Caller holds the qemu-slot lock;
    that is the only lock taken -- s60.run_qemu() (which locks again) is not
    used.
    """
    for p in (LOG, SOCK, PNG):
        if p.exists():
            p.unlink()
    notes = []
    typed = []
    shot = False
    pos_at_shot = None
    threads_typed = False
    threads_pos = 0     # log cursor where the THREADS answer would start
    argv = qemu_argv()
    print(f"== booting {KERNEL} with -vga std + QMP {SOCK.name}", flush=True)
    with open(LOG, "wb") as lf:
        vm = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=lf,
                              stderr=subprocess.STDOUT, env=clean_env())
        try:
            pos, hit = wait_for_any(LOG, [PROMPT], 0, PROMPT_WAIT)
            pos = pos or 0      # never leak a None cursor into the waits below
            if hit is None:
                notes.append(f"no ESHELL prompt within {PROMPT_WAIT:.0f}s; "
                             "nothing was typed, the screen was captured "
                             "anyway")
            else:
                print(f"  [INFO] prompt {PROMPT.decode()!r} seen; typing "
                      f"{len(commands)} chain command(s) then {APP_FAT_NAME}",
                      flush=True)
                for i, name in enumerate(commands, 1):
                    vm.stdin.write(name.encode() + b"\n")
                    vm.stdin.flush()
                    typed.append(name)
                    next_pos, verdict = wait_for_any(LOG, verdict_needles(name),
                                                     pos, CMD_WAIT)
                    if verdict is None:
                        notes.append(f"{name}: no shell verdict within "
                                     f"{CMD_WAIT:.0f}s (console still leased "
                                     "by the previous image?)")
                        print(f"  [WARN] {i}/{len(commands)} {name}: no "
                              "verdict line", flush=True)
                    else:
                        pos = next_pos     # keep the cursor on a timeout
                        print(f"  [INFO] {i}/{len(commands)} {name}: "
                              f"{verdict.decode(errors='replace').strip()}",
                              flush=True)
                vm.stdin.write(APP_FAT_NAME.encode() + b"\n")
                vm.stdin.flush()
                print(f"  [INFO] typed {APP_FAT_NAME}; waiting for its AvKon "
                      "markers (shot taken before it can exit)", flush=True)
                for marker in APP_MARKERS:
                    next_pos, hit = wait_for_any(LOG, [marker], pos, APP_WAIT)
                    if hit is None:
                        notes.append(f"marker missing within {APP_WAIT:.0f}s: "
                                     f"{marker.decode()}")
                        print(f"  [WARN] {marker.decode()!r} not seen",
                              flush=True)
                        break
                    pos = next_pos
                time.sleep(SHOT_SETTLE)
                # Last prompt command before the shot: dump kernel threads so
                # the serial log captures the hung EIKSRVS thread's state.
                # Typed through the same stdin as the launch chain; if the
                # console is leased the command is not consumed, and that is
                # reported honestly below, never forced with a retry.
                threads_typed = False
                try:
                    vm.stdin.write(b"threads\n")
                    vm.stdin.flush()
                    threads_typed = True
                except (BrokenPipeError, OSError) as exc:
                    notes.append(f"THREADS: could not type the command "
                                 f"(guest stdin unavailable: {exc})")
                threads_pos, threads_anchor = wait_for_any(
                    LOG, [THREADS_ANCHOR], pos, THREADS_WAIT)
                if threads_anchor is None:
                    notes.append(f"THREADS: no {THREADS_ANCHOR.decode()!r} "
                                 f"anchor within {THREADS_WAIT:.0f}s "
                                 "(console likely leased by the hung "
                                 "EIKSRVS thread); command not forced")
                if not threads_anchor:
                    threads_pos = pos
            try:
                pos_at_shot = LOG.stat().st_size
            except OSError:
                pos_at_shot = None
            shot = qmp_screendump(SOCK, PNG)
        finally:
            vm.terminate()
            try:
                vm.wait(timeout=5)
            except subprocess.TimeoutExpired:
                vm.kill()
                vm.wait()
    return shot, pos_at_shot, typed, notes, threads_pos, threads_typed


# --- analysis ----------------------------------------------------------------
def prompt_cursor(text):
    for pat in ("GenuineBoot: file server up, svcmgr fallback skipped",
                "C:/>"):
        i = text.find(pat)
        if i >= 0:
            return i
    return 0


def report_chain(text, commands):
    """One row per chain image: shell verdict + e32run r=0 in its segment."""
    print("\n== typed chain launches (shell verdict + loader r=0)")
    cursor = prompt_cursor(text)
    for name in commands:
        pre, verdict, cursor2 = s60.segment_for(text, name, cursor)
        seg = (pre or "") + (verdict or "")
        if cursor2 is not None:
            cursor = cursor2
        launched = bool(verdict and " started (user process, pid=" in verdict)
        validated = "e32run: validate r=0" in seg
        loaded = "e32run: Loaded r=0" in seg
        if launched and validated and loaded:
            detail = verdict.strip()
        elif not verdict:
            detail = "no shell verdict marker: the prompt was gone by this " \
                     "command (console still leased?)"
        else:
            detail = (verdict.strip()
                      + ("" if validated else "; e32run: validate r=0 MISSING")
                      + ("" if loaded else "; e32run: Loaded r=0 MISSING"))
        row(f"{name} launched with r=0", launched and validated and loaded,
            detail)
        for c in s60.loader_complaints(seg):
            info("loader", c)
    return cursor


def report_chain_scope(text, typed, commands):
    """The chain was issued exactly as declared, and the reduction is stated.

    Keeps the reduced chain honest: one row that every declared command really
    went to the prompt, one that the omitted members were not typed, one that
    they produced no shell verdict of their own in the log.
    """
    print("\n== typed chain scope (AvKon prerequisite chain by default)")
    row(f"typed exactly the {len(commands)} chain command(s) this gate "
        "declares",
        typed == commands,
        (f"{len(typed)} written: " + ", ".join(typed)) if typed == commands
        else f"declared {commands}, typed {typed}")
    omitted = chain_omitted(commands)
    row("chain members omitted from this chain were never typed",
        not [n for n in omitted if n in typed],
        ", ".join(omitted) if omitted else "none omitted")
    verdicts = [n for n in omitted
                if f"{n} started (user process, pid=" in text
                or f"{n} (not supported)" in text
                or f"{n}: not found" in text]
    row("omitted chain members produced no shell verdict in the log",
        not verdicts,
        "none" if not verdicts else f"shell verdict for {verdicts}")


def report_app(text_head, cursor_chain, pixels_ok, pixels_detail=""):
    """App started, printed both markers, launched with r=0, and was alive at
    the moment of the screendump.

    The APP_MARKERS are plain RDebug prints, so a stub that prints them while
    drawing nothing would satisfy them; each marker row therefore also demands
    that the final screendump satisfies the non-blank floor (check_nonblank),
    evaluated after the shot.  Markers alone are not proof of pixels.
    """
    print("\n== genuine AvKon app (BCTESTPANE, typed at the prompt)")
    pre, verdict, _ = s60.segment_for(text_head, APP_FAT_NAME, cursor_chain)
    seg = (pre or "") + (verdict or "")
    started = bool(verdict and " started (user process, pid=" in verdict)
    row(f"{APP_FAT_NAME} started (user process)",
        started,
        verdict.strip() if verdict else
        "no shell verdict: the FAT name was not consumed at the prompt")
    row(f"{APP_FAT_NAME} launched with r=0",
        started and "e32run: validate r=0" in seg
        and "e32run: Loaded r=0" in seg,
        "validate r=0, Loaded r=0" if started else "never launched")
    for c in s60.loader_complaints(seg):
        info("loader", c)
    for marker in APP_MARKERS:
        text = marker.decode()
        if text not in text_head:
            row(f"app marker {text!r}", False, "app did not reach that point")
        elif not pixels_ok:
            row(f"app marker {text!r}", False,
                "printed, but the final screendump failed the non-blank "
                f"floor: markers are not proof of pixels ({pixels_detail})")
        else:
            row(f"app marker {text!r}", True)
    if started:
        start_at = text_head.find(APP_FAT_NAME + " started")
        died = [d for d in DEATH_MARKERS if d in text_head[start_at:]]
        row("screendump taken while BCTESTPANE was alive (not post-exit)",
            not died,
            "no death marker before the shot" if not died
            else f"death marker before the shot: {died[:2]}")
    else:
        row("screendump taken while BCTESTPANE was alive (not post-exit)",
            False, "the app never started, so nothing to be alive")
    return seg


def report_rom_database(text_head, typed=()):
    """The staged database, and whether the app's own exists() saw it.

    main.cpp:204-226 asks QFile::exists() for c:/private/20022f35/homescreen.db
    first.  The port substitute for that member (genuine/hsapplication/
    imports/inc/qfile.h) is now a genuine RFs::Connect + RFs::Entry probe of
    the file server, and the database is staged at that path, so the app's own
    "homescreen.db not in ROM!" warning must not appear -- and its "call
    app.exec" marker afterwards proves the branch really ran rather than that
    main() died before it.  No claim is made here about the database's
    contents: it is a copy of the upstream resource, nothing more.

    The branch lives in HSAPPLICATION.E32, which a reduced chain does not type:
    then the file is reported as staged input only, and no app-visible claim is
    made about it.
    """
    print("\n== genuine homescreen database (staged on C:, probed by the app)")
    for _label, src, name in DATA_STAGE:
        row(f"staged from the genuine ROM resource: {Path(name).name}",
            Path(src).exists(), f"{src} -> \\{name}")
    if "HSAPPLICATION.E32" not in typed:
        info("database branch",
             "HSAPPLICATION.E32 is not typed in this chain, so main.cpp's "
             "database branch never runs: the staged file is reported as "
             "staged input only, never as evidence the app could see it")
        return
    if "HSAPPLICATION.E32 started" not in text_head:
        info("database branch",
             "HSAPPLICATION.E32 never started, so main.cpp's database branch "
             "never ran: nothing to read from it")
        return
    warned = ROM_DB_WARNING in text_head
    ran_past = MAIN_RAN_PAST_DB in text_head
    if warned:
        row("main.cpp:210 'homescreen.db not in ROM!' absent up to the shot",
            False,
            "the shim's exists() answered false for the staged path: the file "
            "server did not resolve \\private\\20022f35\\homescreen.db")
    elif ran_past:
        row("main.cpp:210 'homescreen.db not in ROM!' absent up to the shot",
            True,
            "main() ran past the database branch (its 'call app.exec' marker "
            "followed) and the ROM warning never printed")
    else:
        info("database branch",
             "main() printed neither the ROM warning nor its 'call app.exec' "
             "marker before the shot, so the warning's absence is not "
             "evidence either way")
    for label, needle in (
            ("c: probe answered false", "homescreen.db not in c:"),
            ("ROM (z:) probe answered true", "homescreen.db found from z:"),
            ("ROM -> c: copy reported", "homescreen.db copied from ROM to c:"),
            ("private directory created", "c:/private/20022f35/ created.")):
        info(f"database branch: {label}",
             "printed" if needle in text_head else "not printed")


def post_boot_text(pos):
    """Log bytes up to `pos` as NUL-stripped text (binary-safe read).

    The serial log interleaves UTF-16LE names with NUL bytes (a raw grep
    calls it a binary file), and a NUL can split an ASCII needle mid-word;
    stripping NULs collapses both encodings onto the same plain-text
    needles.  Uses the same read_bytes() route the marker waits already
    take; only the window up to the screendump is read, matching the
    harness's assertion window.
    """
    try:
        blob = LOG.read_bytes()
    except OSError:
        return ""
    if pos is not None:
        blob = blob[:pos]
    return blob.replace(b"\x00", b"").decode(errors="replace")


def report_eiksrvs(pos_at_shot, cursor=None):
    """Additive diagnostic rows for the typed genuine EIKSRVS.EXE.

    Three rows: EIKSRVS's own typed-launch start (the shell's "started (user
    process, pid=N" verdict plus the loader's validate/Loaded r=0 pair, the
    same evidence every chain member must show), the !EikAppUiServer publish
    (exec127 ServerCreateWithOptions, positive handle), and the absence of
    the exec128 SessionCreate miss the pre-EIKSRVS log showed (r=-1
    name=<!EikAppUiServer>).  Signatures are quoted from real logs of the
    same mechanisms (see the constants above); if EIKSRVS never ran, these
    rows FAIL with the honest reason rather than pass.
    """
    print("\n== genuine EIKSRVS (typed chain member, !EikAppUiServer "
          "publisher)")
    text = post_boot_text(pos_at_shot)
    if cursor is None:
        cursor = prompt_cursor(text)
    pre, verdict, _ = s60.segment_for(text, EIKSRVS_FAT_NAME, cursor)
    seg = (pre or "") + (verdict or "")
    started = bool(verdict and " started (user process, pid=" in verdict)
    launched = (started and "e32run: validate r=0" in seg
                and "e32run: Loaded r=0" in seg)
    if launched:
        detail = verdict.strip()
    elif verdict:
        detail = (verdict.strip()
                  + ("" if "e32run: validate r=0" in seg
                     else "; e32run: validate r=0 MISSING")
                  + ("" if "e32run: Loaded r=0" in seg
                     else "; e32run: Loaded r=0 MISSING"))
    else:
        detail = "no shell verdict line for EIKSRVS.EXE in the log"
    row("EIKSRVS.EXE started (user process, pid=N) and launched with r=0",
        launched, detail)
    start = text.find(BOOT_WINDOW_ANCHOR)
    post = text[start:] if start >= 0 else text
    published = []
    for ln in post.splitlines():
        if EIKAPPUI_SERVER in ln and SERVER_PUBLISH_PREFIX in ln:
            i = ln.find(SERVER_PUBLISH_PREFIX) + len(SERVER_PUBLISH_PREFIX)
            if i < len(ln) and ln[i].isdigit():
                published.append(ln.strip())
    row("!EikAppUiServer published (ServerCreateWithOptions, positive "
        "handle)",
        bool(published),
        published[0] if published
        else "no exec127 ServerCreateWithOptions line naming "
             "!EikAppUiServer in the post-boot log")
    misses = [ln.strip() for ln in post.splitlines()
              if EIKAPPUI_SERVER in ln and SESSION_MISS_PREFIX in ln]
    row("no SessionCreate miss for !EikAppUiServer (r=-N) post-boot",
        not misses,
        "none" if not misses
        else f"{len(misses)} miss line(s), first: {misses[0]}")


def _names_pid(line, pid):
    """True when a guest log line really names the decimal pid (pid=N)."""
    return re.search(rf"\bpid[=:]\s*{pid}\b", line) is not None


def report_eiksrvs_tail(pos_at_shot):
    """Info-only: print the last TAIL_LINES pre-shot lines tied to EIKSRVS.

    The pid comes from the shell's own "EIKSRVS.EXE started (user process,
    pid=N)" verdict, read through the NUL-stripped post_boot_text() window so
    it is truncated at the screendump.  Three groups are printed, in log
    order: [EIKSRVTRACE]/[CENREPTRACE] lines for that pid or the FEP repo UID
    0x10272618; exec127/exec128/SENDDIAG lines naming that pid; and the last
    TAIL_LINES lines of that pid's activity.  Nothing is asserted here: every
    line is quoted from the guest, and an absent group is reported as none,
    never fabricated.
    """
    print("\n== EIKSRVS tail (pre-shot guest log, info-only)")
    text = post_boot_text(pos_at_shot)
    m = re.search(re.escape(EIKSRVS_FAT_NAME)
                  + r" started \(user process, pid=(\d+)\)", text)
    if not m:
        info("EIKSRVS tail",
             "no EIKSRVS.EXE shell verdict with a pid in the pre-shot log; "
             "no lines attributed")
        return
    pid = int(m.group(1))
    lines = text.splitlines()
    trace = [ln.strip() for ln in lines
             if any(tag in ln for tag in EIKSRV_TRACE_TAGS)
             and (_names_pid(ln, pid) or FEP_REPO_UID.lower() in ln.lower())]
    ipc = [ln.strip() for ln in lines
           if any(tag in ln for tag in EXEC_TAGS) and _names_pid(ln, pid)]
    activity = [ln.strip() for ln in lines if _names_pid(ln, pid)]
    info("EIKSRVS pid from shell verdict", str(pid))
    for label, found in (
            (f"[EIKSRVTRACE]/[CENREPTRACE] (pid or FEP repo UID "
             f"{FEP_REPO_UID})", trace),
            ("exec127/exec128/SENDDIAG naming that pid", ipc)):
        tail = found[-TAIL_LINES:]
        info(f"last {len(tail)} {label} line(s)",
             "none" if not tail else " | ".join(tail))
    tail = activity[-TAIL_LINES:]
    info(f"last {len(tail)} line(s) of pid {pid} activity, in order",
         "none" if not tail else "")
    for i, ln in enumerate(tail, 1):
        info(f"pid {pid} activity[{i}/{len(tail)}]", ln[:220])


def report_threads(pos_at_shot, threads_pos, threads_typed):
    """Info-only: quote THREADS lines whose owner is the EIKSRVS verdict pid.

    The command is typed just before the QMP shot, so its answer lives in the
    log window [threads_pos, pos_at_shot).  The pid comes from the shell's own
    "EIKSRVS.EXE started (user process, pid=N)" verdict, never a guess.  No
    row() calls: this is diagnosis of the hung EIKSRVS thread, not scoring.
    """
    print("\n== THREADS just before the screendump (info-only)")
    if not threads_typed:
        info("THREADS", "command was not typed (guest stdin unavailable)")
        return
    try:
        blob = LOG.read_bytes()
    except OSError as exc:
        info("THREADS", f"serial log unreadable: {exc}")
        return
    end = pos_at_shot if pos_at_shot is not None else len(blob)
    window = blob[threads_pos:end].replace(b"\x00", b"").decode(errors="replace")
    if THREADS_ANCHOR.decode() not in window:
        info("THREADS", f"no {THREADS_ANCHOR.decode()!r} answer in the "
             "pre-shot log (console likely leased; command not forced)")
        return
    m = re.search(re.escape(EIKSRVS_FAT_NAME)
                  + r" started \(user process, pid=(\d+)\)",
                  post_boot_text(pos_at_shot))
    if not m:
        info("THREADS", "no EIKSRVS.EXE verdict pid in the pre-shot log; "
             "no owner lines attributed")
        return
    pid = m.group(1)
    owned = [ln.strip() for ln in window.splitlines()
             if re.search(rf"\bowner[=:]\s*{pid}\b", ln)]
    info("THREADS owner pid", pid)
    info(f"THREADS lines owned by EIKSRVS pid {pid}",
         f"{len(owned)} line(s) from the pre-shot THREADS answer")
    for i, ln in enumerate(owned, 1):
        info(f"THREADS owner={pid} [{i}/{len(owned)}]", ln[:220])


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true",
                    help="print the staged set, typed commands, screendump "
                         "path and assertion plan; boot nothing")
    ap.add_argument("--tag", default="", help="suffix for the output files")
    ap.add_argument("--full-homescreen-chain", action="store_true",
                    help="type all six chain members instead of the four "
                         "prerequisites: also HSAPPLAUNCHER.E32 and "
                         "HSAPPLICATION.E32 (homescreen apps, not "
                         "prerequisites of BCTESTPANE)")
    args = ap.parse_args()

    global DISK, FSIMG, LOG, PNG, SOCK
    if args.tag:
        DISK = OUTDIR / f"s60_phone_ui_{args.tag}.img"
        FSIMG = OUTDIR / f"s60_phone_ui_{args.tag}_fs.img"
        LOG = OUTDIR / f"s60_phone_ui_{args.tag}.log"
        PNG = OUTDIR / f"s60_phone_ui_{args.tag}.png"
        SOCK = OUTDIR / f"s60_phone_ui_{args.tag}.qmp.sock"

    print("== r1_s60_phone_ui_test: S60 phone UI on screen, screenshot proof")
    print("   Boots, types the genuine chain + " + APP_FAT_NAME + ", and reports the")
    print("   guest's own markers and the captured pixels.  No UI is claimed by")
    print("   the harness itself; the PNG is the only pixels evidence.")
    print(f"kernel : {KERNEL}")
    print(f"app    : {APP}")
    print(f"lock   : {LOCK.relative_to(PORT)} (taken once, by this harness)")

    commands = chain_commands(args.full_homescreen_chain)
    omitted = chain_omitted(commands)
    print(f"chain  : {len(commands)} command(s) typed"
          + (f"; not typed: {', '.join(omitted)}"
             if omitted else "; full chain"))
    if not APP.exists():
        print(f"\n  [INFO] {APP_FAT_NAME} is not built yet "
              "(genuine/bctestpane/build_bctestpane.py -- another workstream).")

    try:
        staged = staged_set()
    except OSError as exc:
        print(f"\nRESULT: FAIL (S60 staging pass failed: {exc})")
        return 1

    if args.dry_run:
        typed = list(commands) + [APP_FAT_NAME]
        print(f"\n-- staged set ({len(staged)} files, s60 build_staged + app)")
        for label, src, name in staged:
            mark = "" if Path(src).exists() else "  [MISSING]"
            print(f"   {label:34s} -> \\{name}{mark}")
        print("\n-- genuine data, quoted from the read-only upstream tree "
              "(copied byte for byte, never generated)")
        for label, src, name in DATA_STAGE:
            mark = "" if Path(src).exists() else "  [MISSING]"
            try:
                shown = Path(src).resolve().relative_to(REPO)
            except ValueError:
                shown = Path(src)
            print(f"   \\{name}\n     <- {shown}{mark}")
        print("   (the app's z:/private/20022f35/homescreen.db fallback stays "
              "unstaged: this port mounts one FAT volume, as C:, and has no "
              "ROM drive to point a second letter at)")
        print(f"\n-- typed at the ESHELL prompt {PROMPT.decode()!r}, in order")
        for i, name in enumerate(typed, 1):
            why = ("genuine AvKon app (bare FAT name, no manifest entry)"
                   if name == APP_FAT_NAME else "documented chain")
            print(f"   {i}. {name:26s} {why}")
        if omitted:
            print(f"   -- not typed ({len(omitted)}): " + ", ".join(omitted)
                  + "  (homescreen apps are consumers of this chain, not "
                  "prerequisites of " + APP_FAT_NAME
                  + "; AKNSKINSRVMAIN is excluded: it dies with a #PF "
                    "holding the console and the rebuilt BCTESTPANE no "
                    "longer connects to !AknSkinServer)")
        print("\n-- typed-command gating (no blind sleeps)")
        for name in commands:
            print(f"   {name:26s} -> wait <= {CMD_WAIT:.0f}s for "
                  f"'{name} started (user process, pid=' / ': not found' / "
                  f"'({name} <err>)'")
        print(f"   {APP_FAT_NAME:26s} -> wait <= {APP_WAIT:.0f}s for its "
              "AvKon markers, settle "
              f"{SHOT_SETTLE:.0f}s, then screendump while it is alive")
        print("\n-- screendump (no int10 switch-back, no prompt typed at "
              "after the app is up)")
        print(f"   QMP: unix:{SOCK}")
        print(f'   -> {PNG} ({{"execute":"screendump", "format":"png"}})')
        print("\n-- assertions a real run performs")
        print("   ESHELL banner; serial prompt reached")
        for name in commands:
            print(f"   {name:26s} shell 'started (user process, pid=)' + "
                  "e32run validate r=0 + Loaded r=0")
        print(f"   {APP_FAT_NAME:26s} started, both AvKon markers, alive at "
              "the shot (no death marker before it)")
        print("   EIKSRVS.EXE (typed)       started (user process, pid=N) + "
              "e32run validate r=0 + Loaded r=0; "
              "!EikAppUiServer published (exec127 ServerCreateWithOptions, "
              "positive handle); no exec128 SessionCreate r=-N miss")
        print("   EIKSRVS tail (info-only, no scoring): last 10 pre-shot lines "
              "named by the verdict pid, [EIKSRVTRACE]/[CENREPTRACE] for that "
              "pid or FEP repo UID 0x10272618, and exec127/exec128/SENDDIAG "
              "naming that pid")
        if "HSAPPLICATION.E32" in commands:
            print(f"   HOMESCREEN.DB                 main.cpp:210 "
                  f"'{ROM_DB_WARNING}' absent once main() ran past the "
                  "database branch (the staged \\private\\20022f35\\"
                  "homescreen.db answering the genuine RFs::Entry probe)")
        else:
            print("   HOMESCREEN.DB                 staged only: the branch "
                  "lives in HSAPPLICATION.E32, which this chain does not type")
        print("   no " + " / ".join(FAULT_KEYS) + " line up to the shot")
        print(f"   PNG produced; non-blank: >= {MIN_DISTINCT} distinct "
              f"colours and largest colour <= {MAX_DOMINANT_SHARE:.1%} of the "
              f"frame ({MIN_W}x{MIN_H} minimum)")
        print("   NOT asserted: any quadrant art or pinned chrome geometry -- "
              "those pixels come from genuine AVKON/EIKCORE")
        print("\ntimeline: boot; prompt (<=%ss); %d commands at <=%ss each; "
              "%s (<=%ss); settle %ss; THREADS (<=%ss); QMP screendump"
              % (PROMPT_WAIT, len(commands), CMD_WAIT, APP_FAT_NAME,
                 APP_WAIT, SHOT_SETTLE, THREADS_WAIT))
        print("   THREADS (info-only, no scoring): type 'threads' after the "
              f"settle, wait <= {THREADS_WAIT:.0f}s for "
              f"{THREADS_ANCHOR.decode()!r}, then quote the pre-shot "
              "THREADS lines owned by the EIKSRVS shell-verdict pid")
        print(f"real mode: flock({LOCK.relative_to(PORT)}) taken here only + "
              "clean_env (LD_LIBRARY_PATH, R1_FS_CHANNEL removed)")
        print("\nRESULT: DRY-RUN (no QEMU launched, nothing booted, no UI or "
              "stock-S60 claim made)")
        return 0

    clean_process_env()
    if not APP.exists():
        print(f"\nRESULT: FAIL ({APP_FAT_NAME} is not built; nothing to prove "
              "until the genuine app exists)")
        return 1
    for tool in ("qemu-system-i386", "mkfs.fat", "mmd", "mcopy", "mdir"):
        if not shutil.which(tool):
            print(f"\nRESULT: FAIL (required tool missing: {tool})")
            return 1
    try:
        import PIL  # noqa: F401
    except Exception as exc:
        print(f"\nRESULT: FAIL (Pillow required for the non-blank check: {exc})")
        return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)
    if not stage_disk(staged):
        print("\nRESULT: FAIL (staging)")
        return 1

    with _qemu_slot():
        (shot, pos_at_shot, typed, notes, threads_pos,
         threads_typed) = boot_and_drive(commands)

    text = LOG.read_text(errors="replace") if LOG.exists() else ""
    if not text.strip():
        print("\nRESULT: FAIL (empty serial log)")
        return 1
    for n in notes:
        info("drive", n)

    print("\n== boot chain anchors")
    for needle, label in (
            ("KERN spawning genuine boot DThread", "boot DThread spawned"),
            ("GenuineBoot: probing boot volume", "boot list probing the volume"),
            ("GenuineBoot: file server up, svcmgr fallback skipped",
             "boot list ran to completion"),
            ("ESHELL 0.01(4011)", "genuine ESHELL banner"),
            (PROMPT.decode(), "serial prompt")):
        row(label, needle in text, "")

    cursor_chain = report_chain(text, commands)

    # Everything up to the shot: that is the window under test.  Anything the
    # guest prints after it is teardown and is reported, not asserted.
    head = text
    if pos_at_shot is not None:
        head = LOG.read_bytes()[:pos_at_shot].decode(errors="replace")
    report_chain_scope(text, typed, commands)
    # The marker rows in report_app are honest only against the captured
    # pixels: evaluate the non-blank floor once, after the shot, and hand the
    # verdict to the app report so a printed marker can never PASS on its own.
    pixels_ok, pixels_detail = False, "no screendump to check"
    if shot:
        pixels_ok, pixels_detail, _ = check_nonblank(PNG)
    report_app(head, cursor_chain, pixels_ok, pixels_detail)
    report_rom_database(head, typed)
    report_eiksrvs(pos_at_shot)
    report_eiksrvs_tail(pos_at_shot)
    report_threads(pos_at_shot, threads_pos, threads_typed)

    print("\n== faults up to the screendump")
    faults = [ln.strip() for ln in head.splitlines()
              if any(k in ln for k in FAULT_KEYS)]
    row("no guest exception / panic / FAULT / #PF before the shot",
        not faults,
        "clean" if not faults else f"{len(faults)} line(s): {faults[:3]}")
    if faults:
        print("== fault excerpt")
        for ln in faults[:12]:
            print("   ", ln[:220])
        # The kernel already resolves the faulting user stack into [PFDIAG]
        # rows (mmu/pd.cpp:470-513) and dumps the vtable/object words into
        # [PFREG] rows (mmu/pd.cpp:366-390) for the 0xf0000000..0xf0100000
        # window.  Those rows carry no FAULT_KEYS token, so a plain filtered
        # excerpt hides the one line that names the failing function.  Print
        # them verbatim from the same pre-shot window: a PASS or FAIL verdict
        # still depends only on `faults`, never on these diagnostics.
        diag = [ln.strip() for ln in head.splitlines()
                if any(k in ln for k in ("[PFDIAG]", "[PFREG]", "[UDDIAG]",
                                         "PD: #PF eip in codeseg",
                                         "PD: #PF cr2 in chunk"))]
        if diag:
            print("== resolved page-fault diagnostics (pre-shot)")
            for ln in diag[:40]:
                print("   ", ln[:220])
    tail_faults = [ln.strip() for ln in text.splitlines()
                   if any(k in ln for k in FAULT_KEYS)]
    if len(tail_faults) > len(faults):
        info("fault lines after the shot (teardown, not asserted)",
             str(tail_faults[len(faults):][:3]))

    print("\n== screenshot")
    row("QMP screendump produced a PNG", shot, str(PNG))
    if shot:
        ok, detail, _ = check_nonblank(PNG)
        row("framebuffer is not blank (several colours, no solid fill)", ok,
            detail)
        print(f"   INSPECT: {PNG}")
    else:
        row("framebuffer is not blank (several colours, no solid fill)", False,
            "no screendump to check")

    print(f"\nserial log: {LOG}")
    if PNG.exists():
        print(f"screendump: {PNG}  (open it: this is the only pixels evidence)")
    failed = [r for r in rows if not r[0]]
    print(f"\n{len(rows) - len(failed)} PASS, {len(failed)} FAIL")
    if failed:
        print("\nRESULT: FAIL")
        return 1
    print("\nRESULT: PASS (chain launched with r=0 and a non-blank "
          "framebuffer was captured)")
    print("NOTE: a PASS means something was drawn.  It does NOT prove the "
          "stock S60 5th-edition phone UI -- inspect the PNG; that claim needs "
          "the genuine app's own chrome on screen.")
    return 0


@contextlib.contextmanager
def _qemu_slot():
    """The only lock this harness takes: never combined with s60.run_qemu()."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


if __name__ == "__main__":
    sys.exit(main())
