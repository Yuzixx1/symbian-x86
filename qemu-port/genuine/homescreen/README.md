# genuine/homescreen -- the S60 homescreen content server (CAMENU + CAMENUSERVER)

Genuine-source build of the homescreen's content/menu service from
`upstream-symbian/oss.FCL.sf.mw.homescreensrv/contentstorage` (read-only),
using the proven genuine-source pipeline (`tools/genuine_build.py`
conventions, `genuine/pack_multi.py` PE2 packing, two-pass IAT link).

## Images

| image | MMP | UID1 / UID2 / UID3 | exports | PE2 imports |
|---|---|---|---|---|
| `CAMENU.DLL`  | `contentstorage/group/camenu.mmp` | 0x10000079 / 0x1000008D / 0x20022F8D | 27 positional, all genuine | 151 slots from euser, efsrv, estor, bafl, apparc, apgrfx |
| `CAMENUSERVER.E32` | `contentstorage/group/camenusrv.mmp` | 0x1000007A / 0x1000008C / 0x20022F90 | none (exe) | 7 slots: camenu ord 1 (RunCaServer) + euser |

Compiled in (APMIME precedent, `genuine/aplist`): the nine `cautils`
translation units and the casrvmgr plugin loader
(`casrv/casrvmgr/src/casrvmanager.cpp`) -- genuine sources, no substitutes.

## Substitute headers (`imports/inc/`, PORT GLUE -- not upstream source)

* `hbtextresolversymbian.h` -- HB (Orbit) text resolver surface.
* `sysutil.h`, `driveinfo.h` -- S60 SysUtil / DriveInfo statics.
* `usif/scr/scr.h`, `usif/sif/sifnotification.h` -- SCR client + SIF notifier.
* `mmf/common/mmfcontrollerpluginresolver.h` -- cleanup-push template only.
* `estor.h` -- forwarder to the genuine store headers (shadowing the
  simplified uikon/gdi import-tree stubs).
* `avkon.mbg` -- empty stand-in for the legacy bitmap MBG include.

## Stub bodies (`imports/*.cpp`)

`hs_stubs.cpp` fails every absent provider API closed (KErrNotSupported /
EFalse): no SIF operations server, no ECom server, no sqlite storage engine
in this chunk, so `CaStorageFactory::NewDatabaseL` leaves and the menu model
stays empty until a real storage engine chunk lands. `port_shims.cpp`
supplies the static operator new/delete arena (same shape as
`genuine/aplist/imports/port_shims.cpp`) and `E32MissingExportTrap`.

## Verify

```
python3 tools/r1_genuine_homescreen_test.py             # build, then verify
python3 tools/r1_genuine_homescreen_test.py --no-build  # verify existing images
python3 genuine/homescreen/build_homescreen.py --compile-only  # stubs report
```

Checks: `tools/e32read.py` validity; UID frame (UID1/UID2/UID3 from the
MMPs); the export directory matched POSITIONALLY against the genuine
`contentstorage/eabi/camenuu.def` (27/27); the UTF-16 `"!CASRV"` server name
(casrvdef.h `KCaSrvName`) in the image; CAMENUSERVER's PE2 import section
names camenu ordinal 1 (RunCaServer) + euser only; kernelhwsrv/ and
upstream-symbian/ provenance clean.
