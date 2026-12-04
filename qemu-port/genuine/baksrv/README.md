# genuine/baksrv — BAKSRV.DLL + BAKSRVS.EXE (real PE2 images)

The genuine BAFL **backup server**: the `!BackupServer` every
`CBaBackupSessionWrapper` client connects to.  FeatMgrServer.exe dies without
it — `featmgrserver.cpp:82` `CBaBackupSessionWrapper::NewL()` leaves
KErrNotFound when `babackup.cpp:63-83` `RBaBackupSession::Connect()` cannot
`CreateSession("!BackupServer")` and `StartServer()`'s
`RProcess::Create("baksrvs")` finds no image, and that leave kills the whole
Feature Manager server (RunServerL TRAP), so every `FeatureSupported` answer
then fails closed.  APSEXE and ECOMSERVER tolerate the absence (their leaves
are trapped); the Feature Manager does not.

## Source of truth — all read-only, never written

| MMP | repo path | TARGET |
| --- | --- | --- |
| `group/Baksrv.mmp` | `oss.FCL.sf.os.ossrv/…/apputils` | `baksrv.dll`, TARGETTYPE dll, UID `0x1000008D 0x10004901`, CAPABILITY TrustedUI ProtServ, deffile `baksrv2.def` (`eabi/baksrv2u.def`), sources `src/{Baksrv,patchdata,ClientMessageSchema}.cpp`, LIBRARY euser bafl bsul |
| `group/Baksrvs.mmp` | same tree | `baksrvs.exe`, TARGETTYPE exe, UID `0x1000008D 0x10004900`, CAPABILITY ProtServ, EPOCSTACKSIZE `0x5000`, source `src/Baksrvs.cpp`, LIBRARY euser baksrv |

`bsul.lib` is not a separate image here: its two genuine sources
(`bsul/src/clientmessage.cpp`, `bsul/src/ccacheddriveinfo.cpp`, exactly
`bsul/group/bsul.mmp`'s list) are compiled INTO `baksrv.dll` — the same
precedent `genuine/ecom` set (ECOMSERVER compiles `ccacheddriveinfo.cpp` in)
and `genuine/bafl` (BAFL compiles the store USTRM sources in).  `baksrv2u.def`
names no bsul symbol, so nothing bsul-defined is exported.

`baksrvs.cpp` `RunServerL` publishes the thread name `!BackupServer`
(`backup_std.h:24`), then `TFindThread("*Wserv")` (`KWSERVThreadName`,
graphics `W32STD.H:43`): with no window server it constructs the plain
in-process `CBaBackupServer`; with one it `RLibrary::Load`s
`eikbackupsrv.dll` and `Lookup(1)`s `CEikServBackupServer::NewL` — the
window-list-monitoring variant `genuine/uikon`'s `eikbackupsrv` module builds
and stages.  This port's window server thread is named exactly `Wserv`
(`genuine/wserv` WSTOP.CPP:1171), so the eikbackupsrv branch is the live one.

## Build

```sh
cd qemu-port
python3 genuine/baksrv/build_baksrv.py     # baksrv then baksrvs, in order
```

`baksrvs` binds its `CBaBackupServer::NewL` import to `BAKSRV.DLL`'s
`baksrv2u.def` ordinal 6, so `baksrv` must be built (and resident in
`genuine/build/`) first; the build enforces that.

Port-owned files (the whole of this directory):

| file | what it is |
| --- | --- |
| `build_baksrv.py` | the build (conventions from `tools/genuine_build.py`, `genuine/pack_multi.py`, the `genuine/bafl` DLL and `genuine/featmgrserver` EXE pipelines) |
| `link_exe_baksrvs.ld` | EXE link layout: code `0x400000`, data `0x500000`, no export pad |
| `port_entry.cpp` | `app_main` → `E32Main`, the port loader's entry (one tail call) |
| `imports/port_shims.cpp` | the freeing `operator delete` family (EUSER exports none) + `E32MissingExportTrap` |
| `imports/dll_tls.cpp` | genuine per-DLL TLS keyed on this image's UID3 `0x10004901` (the uikon `dll_tls.cpp` recipe) |

## Image identity (measured)

```
BAKSRV.DLL    uid 0x10000079 0x1000008d 0x10004901, 49 exports (baksrv2u.def;
              ords 30-35 _ZTI/_ZTV and 36-39 ABSENT trapped at their genuine
              ordinal), 118 imports / 3 providers (euser, bafl, efsrv)
BAKSRVS.EXE   uid 0x1000007a 0x1000008d 0x10004900, stack 0x5000,
              28 imports / 2 providers (euser, baksrv; CBaBackupServer::NewL @ 6)
```

## How it launches (no boot list entry, ever)

`babackup.cpp:86` `RBaBackupSession::StartServer` does
`RProcess::Create("baksrvs")` — a bare name with no extension, exactly as the
genuine loader server extends it (`sf_ldr.cpp:1044`
`ldrReq.AddFileExtension(KFileExtensionExe)`); the port's ELoadProcess shim
implements the same genuine step, then finds the staged `\BAKSRVS.EXE` via
`FatReadPath`.  Staged by `s60stage/manifest.json` (BAKSRV, BAKSRVS,
EIKBACKUPSRV); never typed at the prompt.
