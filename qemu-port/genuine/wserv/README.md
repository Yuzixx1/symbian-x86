# Genuine window server: WSERV.E32 + WS32.DLL

Build glue for the classic (non-NGA) Symbian window server and its client
library, compiled from read-only upstream sources in
`upstream-symbian/oss.FCL.sf.os.graphics/windowing/windowserver`. Nothing
upstream is edited; nothing is copied into `kernelhwsrv/`.

```
python3 genuine/wserv/build_wserv.py                 # both images
python3 genuine/wserv/build_wserv.py --module ws32   # client library only
python3 genuine/wserv/build_wserv.py --compile-only  # compile + report only
python3 tools/r1_genuine_wserv_test.py               # the gate (no QEMU)
```

Outputs: `genuine/build/WS32.DLL`, `genuine/build/WSERV.E32` (both packed; see
*Open blocker* below).

## What comes from where

| Image | MMP (read-only) | Sources | Exports |
|---|---|---|---|
| `WSERV.E32` | `group/wserv_nonnga.mmp` | `nonnga/SERVER` (42 files) + `SERVER/w32cmd.h`; `w32_nonnga.mmp`'s `ektran.lib` is the genuine `kernelhwsrv/kernel/eka/ewsrv/{ky_capt,ky_tran}.cpp` | none (an EXE) |
| `WS32.DLL` | `group/w32_nonnga.mmp` | `nonnga/CLIENT` (15 files) | `eabi/WS322U.DEF`, 661 slots |

`group/ws32lib.mmp` is the implib for the same `WS322U.DEF` (nothing to build
here); `group/ws32_switch.mmp` / `wserv_switch.mmp` are WINS-only switch units
for the emulator, and the NGA variants are the `nga/` tree - out of scope for
this classic screen-driver path, exactly as for genuine EWSRV.

Build conventions (flags, define set, include roots, link bases, `parse_def`,
`CODE_BASE`, PE2 packing) are the proven ones from `tools/genuine_build.py` and
`genuine/pack_multi.py`; the casefold include tree and the export-pad pattern
follow `genuine/gdi/build_gdi.py`.

## Port-owned source copies (`patched/`) and the heap/stack stamp

`build_wserv.py` compiles each module through a generated source view
(`genuine/wserv/src/<upstream dir>/`: symlinks to the read-only upstream files,
with any file under `patched/` copied on top), the same mechanism
`genuine/fbs/build_fbs.py` uses for `FBSTOP.CPP`. Nothing upstream is edited;
quoted includes still resolve because gcc resolves `"..."` relative to the path
it opened.

| Patched file | Why |
|---|---|
| `WSTOP.CPP` | startup markers. `E32Main` (WSTOP.CPP:1029-1033) traps `CWsTop::RunServerL` and turns *any* leave into `WS_PANIC_ALWAYS(EWsPanicFailedToInitialise)`, a bare panic number with no error code and no call site. Every step of `InitStaticsL` now sits under a `TRAPD`-style `WS_PORT_TRAP` that prints `WSERV: [WSTOP] enter <step>` / `leave <step> r=<code>` and then re-leaves the same code, so behaviour is unchanged and the failing call is named. The leave code is also printed before the panic. |
| `INIFILE.CPP` | markers inside `CIniFile::ConstructL` (`RFs::Connect`, session up, search path, `FindByPath`, found, `Open`, parsing, parsed) so the ini path reports its own result codes. |
| `SERVER.CPP` | retires the `CDefaultAnimationScheduler::CKickBack` idle thread: `ConstructL`'s `iWservThread.Open` / `iIdleThread.Create` / `Resume` body becomes a no-op (the port cannot dispatch `RThread::Create` from the first client connect). Drops exactly three euser imports no other source references (`RThread::Open`, `RThread::Create`, `RThread::Resume`), so the shipped server is 572 IAT slots, not the genuine MMP's 575 (euser 430 -> 427). Animation falls back to `iTick` (`CPeriodic`). |
| `RWS.CPP` | client-side probe around `RWsSession::FindWindowGroupIdentifier` (`RDebug::Printf` ENTER/EXIT) — WS32.DLL only. |

Both WSTOP/INIFILE add no import slots (`RDebug::Printf` is already imported),
so the shipped 572-slot shape holds; adding *any* extra `RFs` call to a probe
does break it, so probes are kept out of the shipped image.

`build_wserv.py` also stamps `EPOCHEAPSIZE`/`EPOCSTACKSIZE` from
`wserv_nonnga.mmp:35,38` (`0x4000` / `0x00010000 0x00300000`) into the packed
header (+56/+60/+64) and recomputes the image CRC. `pack_multi.py` otherwise
stamps the generic 4K/1M/8K triple, which leaves ~3 KiB usable after hybrid-heap
bookkeeping — measured in-guest as `avail 2996` before the fix and `avail 62260`
after (same pattern as `build_fbs.py` for FBSERV's MMP values).

## Substitute headers (`imports/inc`, hand-written)

SDK headers that this tree does not ship are re-declared so the genuine sources
compile. Each one says so at the top:

| Header | Why | Consequence |
|---|---|---|
| `s32strm.h`, `s32std.h`, `s32file.h`, `s32mem.h`, `estor.h`, `openfont.h`, `fntstore.h`, `barsc.h`, `barsread.h`, `bautils.h`, `linkedfonts.h`, `shaperparams.h`, `OpenSystemTrace.h` | ESTOR/FNTSTR/BAFL are absent; `w32std.h` and the GDI/FBS headers include them | shared verbatim with `genuine/gdi/imports/inc` (same substitute set), plus `TStreamPos`/`MStreamBuf`/`RBuf*Stream` for `gc.cpp` |
| `babitflags.h` | BAFL bit-flag header; `W32STD.H` and `wsdisplaymapping.h` use `TBitFlags`/`TBitFlags32` | a 4-byte flag-word class with the SDK member names |
| `ecom.h` | ECOM plugin framework; `wspluginmanager.cpp` uses `REComSession` without including it upstream | force-included for the C++ sources; the shims return NULL, which the caller turns into `KErrNotFound` |

## Substitute implementations (`imports/*.cpp`)

* `stream_shims.cpp` - in-memory `RReadStream`/`RWriteStream`/`RBuf*Stream` over
  descriptors and over the genuine `CBufBase` (whose `Write`/`InsertL`/`ExpandL`
  are real EUSER exports). Descriptor format: 32-bit byte count + bytes.
* `ecom_shims.cpp` - `REComSession::CreateImplementationL` returns NULL (no ECOM
  in the tree), so a plugin request leaves with `KErrNotFound` instead of
  fabricating an instance.
* `port_shims.cpp` - `Dll::Tls/SetTls/FreeTls` bound to the genuine
  `UserSvr::Dll*Tls` primitives (EUSER exports the primitives, not the
  wrappers), `operator new`/sized `operator delete` over `User::Alloc/Free`, and
  `WservMissingExportTrap` for the export slots listed below.

## Export slots with no source in this tree

`WS322U.DEF` exports 25 slots that the shipped sources cannot produce. Their
ordinals are kept - dropping one would shift every later export - and each slot
points at `WservMissingExportTrap`, which panics with its ordinal:

* `_ZTI*` typeinfo objects (the ARM/EABI build emitted them; these images are
  `-fno-rtti`, and EUSER exports no typeinfo for `CBase`/`CActive`);
* `RWindowBase`'s background-overlay API, `RWsSession`'s overlay/effect API and
  `CWindowGc::DrawResource` - declared by the `.def`, implemented by no file in
  the OSS drop;
* `RegisterEffect`/`OverrideEffects`, whose `.def` mangling names a flag type
  (`...10TBitFlagsTImE`) that the shipped `W32STD.H` does not declare
  (`TBitFlags`), so no source here can produce those exact symbols.

`genuine/wserv/obj/ws32_traps.json` records the list;
`tools/r1_genuine_wserv_test.py` reports it.

## Booted: WSERV.E32 is the sole window server

WSERV packs as 7 providers / 572 IAT slots (genuine MMP 575 minus the
`SERVER.CPP` idle-thread patch's three `RThread` euser imports) and the loader
binds it (`GenuineBoot: WSERV.E32 r=0`). `variant/e32load.cpp`
`kGenuineBootList` launches it *instead of* `EWSRV.E32`, in genuine order
between `FBSERV.E32` and `ESHELL.E32`, with `iGraphics=ETrue` and the genuine
system-starter command line `-NOSHELL`. The resident `EWSRV.E32` is the EKA2
drop's ECONS console server (its message 0 is `EConsoleCreate`), not a WS32
window server, and it used to own `K::TheWindowServerProcess`, so WSERV's own
`UserSvr::WsRegisterThread()` (WSTOP.CPP:995) came back KERN-EXEC 1
(`EAccessDenied`). One window server, and it is this one.

Two loader-side plumbing points WSERV needs, both in `variant/e32load.cpp`
`E32Run` (nothing here fakes the server, the server does its own work):

* **Process full file name.** `pinfo.iFileName` must be the drive-qualified
  image name (`C:\WSERV.E32`), as a real loader passes it: `DCodeSeg::Create`
  stores it and `RProcess::FileName()` returns it. With the bare 8.3 name the
  string is drive-less, and `CIniFile::IniFileSearchPathLC`
  (nonnga/SERVER/INIFILE.CPP:210-213) does `TParsePtrC`/`TDriveUnit(myDrive
  .Drive())` on it: `Drive()` of a drive-less name is empty, `TDriveUnit`'s
  ctor indexes `TDes16[0]` (kernelhwsrv/userlibandfileserver/fileserver/sfsrv
  /cl_drive.cpp:52) and the server died with **USER panic 9,
  ETDes16IndexOutOfRange** before its first line.
* **Command line.** `-NOSHELL` (WSTOP.CPP:355-372) is what tells the server the
  system starter owns the UI shell; without it `startShell` stays true and
  `CWsTop::StartShell()` (WSTOP.CPP:553) keeps relaunching a shell this port
  does not ship.

## Former blocker (RESOLVED 2026-12-02): `CIniFile::NewL` left KErrNotFound

History: with the loader points fixed the server ran its own
`CWsTop::InitStaticsL` and stopped at its *own* honest panic,
`WServ internal Panic EWsPanicFailedToInitialise` (WSTOP.CPP:1032). The
markers named the leaving call and its code:

```
WSERV: [WSTOP] enter 04 CIniFile::NewL
WSERV: [INI] ConstructL: RFs::Connect
WSERV: [INI] ConstructL: file server session up
WSERV: [INI] search path 'C:\SYSTEM\DATA\;Z:\SYSTEM\DATA\'
WSERV: [INI] FindByPath r=-1
WSERV: [WSTOP] leave 04 CIniFile::NewL r=-1
WSERV: [WSTOP] RunServerL: InitStaticsL r=-1
WSERV: [WSTOP] E32Main: RunServerL left r=-1 -> EWsPanicFailedToInitialise
```

So the failing call is `TFindFile::FindByPath(_L("WSINI.INI"), searchPath)` in
`CIniFile::ConstructL` (INIFILE.CPP:258) with **`err == KErrNotFound (-1)`** —
not `KErrNoMemory`. Measured in-guest (`RFs`, ring 3, session = the real
`!FileServer`):

| Call | r |
|---|---|
| `RFs::Connect` | 0 |
| `RFs::Volume(C:)` | 0 (size 99097600, free 91623488 — FAT/BPB read fine) |
| `RFs::SessionPath` | 0, `C:\Private` |
| `Entry("C:\WSERV.E32")` | **-1** KErrNotFound |
| `Entry("C:\WSINI.INI")` | **-1** (the file is at the volume root) |
| `Entry("C:\SYSTEM")` | **-1** (the directory holding the ini) |
| `Entry("C:\SYSTEM\DATA")` | **-12** KErrPathNotFound |
| `Entry("C:\SYSTEM\DATA\WSINI.INI")` | **-12** |
| `RFile::Open("C:\SYSTEM\DATA\WSINI.INI")` | **-12** |
| `FindByPath("WSINI.INI", "C:\SYSTEM\DATA\")` | -1 |
| `GetDir("C:\SYSTEM\DATA\")` | **-12** |
| `FindByPath("WSINI.INI", "C:\SYSTEM\DATA\;Z:\SYSTEM\DATA\")` | -1 |

`IniFileSearchPathLC` is not at fault: the built path is 31 chars,
`C:\SYSTEM\DATA\;Z:\SYSTEM\DATA\` (verified character by character), and one
`'C:\SYSTEM'` entry would have satisfied the first segment.

The pattern is that **no top-level name on C: resolves at all** — not the ini,
not `\SYSTEM`, not `\resource`, not `C:\WSERV.E32` (a file the *kernel's* own
`FatReadPath` reads from the same image at every boot). Names below a
non-existent directory correctly give `KErrPathNotFound`, so path parsing and
drive lookup work; only directory entries are invisible. That is the guest
file server / F32 (`LOCALFS.FSY` + the `genuine/efile` glue), not this chunk: no
window-server change can make `RFs` find a name. Staging `WSINI.INI` at
`\SYSTEM\DATA\` (done: `mdir ::SYSTEM/DATA` shows `WSINI INI 76`) is necessary
but cannot show through until root entry lookup works.

Expected serial lines once it does (today's lines up to `FindByPath` plus):
`WSERV: [INI] found 'C:\SYSTEM\DATA\WSINI.INI'`, `WSERV: [INI] Open r=0`,
`WSERV: [INI] parsed, screens=1`, `[WSTOP] 09 CWindowServer::NewL r=0`,
`[WSTOP] 12 iServer->StartL(KWSERVServerName) r=0` with the kernel's `exec127
ServerCreateWithOptions ... name=<Windowserver>`, then `[WSTOP] RunServerL:
statics up, memory manager` / `scheduler starting` and no
`EWsPanicFailedToInitialise` line at all.
`tools/r1_genuine_gui_boot_test.py` reports everything up to the launch:
`WSERV.E32 launched (r=0, pid=19)`, `WSERV.E32 loaded and bound (575 import
slots)`, no kernel-reported user faults, with the one FAIL being the
`EWsPanicFailedToInitialise` line above.

**Resolution (measured, 2026-12-02 serial log, two boots):** the F32
root-entry lookup was fixed in the `genuine/efile` / `genuine/efat32` glue
(resource-bridge wave; the `[DIRDIAG]`/`[MNTDIA]`/`[MTCHDIAG]` markers are
theirs) and `WSINI.INI` is staged at `::SYSTEM/DATA/WSINI.INI` on the boot FAT
image. Since then every step of `InitStaticsL` returns `r=0`, including 04:

```
WSERV: [WSTOP] leave 04 CIniFile::NewL r=0
WSERV: [WSTOP] 04 CIniFile screens=1
WSERV: [WSTOP] enter 12 iServer->StartL(KWSERVServerName)
exec127 ServerCreateWithOptions: r=1576271873 pid=19 name=<!Windowserver> thr=20
WSERV: [WSTOP] leave 12 iServer->StartL(KWSERVServerName) r=0
WSERV: [WSTOP] InitStaticsL: complete
WSERV: [WSTOP] RunServerL: InitStaticsL r=0
WSERV: [WSTOP] RunServerL: statics up, memory manager
WSERV: [WSTOP] RunServerL: scheduler starting
GenuineBoot: WSERV.E32 r=0 pid=19
```

Serving is proven by the kernel exec trace: clients create sessions and
exchange messages with the published server, e.g.
`exec128 SessionCreate: r=1791164417 pid=27 name=<!Windowserver> thr=28` and
repeated `SENDDIAG: n=117 pid=27 exec77 h=6ac30001 fn=4 srv=!Windowserver r=0`
from EIKSRVS/CDL, plus a second client
(`exec128 SessionCreate: r=1160970243 pid=30 name=<!Windowserver>`).
No `EWsPanicFailedToInitialise` line appears at all.

What does not work yet is above WSERV: EIKSRVS.EXE never publishes
`!EikAppUiServer`, BCTESTPANE.E32 is killed before its UI constructs, and the
framebuffer stays blank (`tools/r1_s60_phone_ui_test.py`: 32 PASS / 5 FAIL).
A late `FAULT: KERN 0x0000000f (15)` (`K::EPanicWhileKernelLocked`,
kernelhwsrv `kern_priv.h`) also fires near teardown when a kill-path exec is
entered with the kernel lock held — a kill-shim/loader issue, not WSERV.

