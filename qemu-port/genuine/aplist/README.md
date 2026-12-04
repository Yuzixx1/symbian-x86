# genuine/aplist -- genuine APLIST.DLL and APSERV.DLL

The AppArc application-list client (`APLIST.DLL`) and the AppArc server body
(`APSERV.DLL`), built from the **unmodified** upstream sources in
`upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture` (read-only)
with the port's genuine-source pipeline.

| image | MMP | UID1 / UID2 / UID3 | exports | PE2 imports |
|---|---|---|---|---|
| `APLIST.DLL` | `group/APLIST.MMP` | 0x10000079 / 0x1000008D / 0x11003A3C | 107 (92 genuine, 15 trapped) | 240 slots from 8 providers |
| `APSERV.DLL` | `group/APSERV.MMP` | 0x10000079 / 0x1000008D / 0x10003A3E | 68 (40 genuine, 28 trapped) | 367 slots from 9 providers |

`APSERV.DLL` is the `!AppListServer` server: `apserv/apsserv.h`'s
`KAppListServerName` is compiled in (verified as UTF-16 in the image) and
`ApaServThreadStart` (`apserv/APSSTART.CPP`) is implemented at its genuine
ordinal, so APSTART/thread launchers can start it. It carries the MMP's
`TARGETTYPE DLL` because the export directory is what APLIST/EIKSRV bind
`apserv.lib` ordinals against (the port loader rejects exports on non-DLL
images, `variant/e32load.cpp:407`); the launch path itself is not part of this
chunk.

## Build

```
python3 genuine/aplist/build_aplist.py                  # both images
python3 genuine/aplist/build_aplist.py --compile-only    # compile + report imports/stubs
python3 tools/r1_genuine_aplist_test.py                  # build, then verify all checks
```

Outputs: `genuine/build/APLIST.DLL`, `genuine/build/APSERV.DLL`.
`inc/` (case-folded include tree) and `obj/` are build artifacts of the script.

Conventions are inherited, not re-invented: compile flags, define set, CODE_BASE
and the `.def` grammar come from `tools/genuine_build.py`; PE2 packing with N
provider blocks from `genuine/pack_multi.py`; the two-pass link that produces an
image with **both** many imports and a genuine export directory is the one
`genuine/uikon/build_uikon.py` and `genuine/gdi/build_gdi.py` use.
`link_dll_aplist.ld` is `../link_dll.ld` plus the discard of
`.init_array`/`.ctors`, which the compiled-in APMIME units emit and this port has
no crt to run.

## Where the code comes from

MMP `SOURCE`s, verbatim (non-`SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK` branch, so
`aplappregfinder.cpp` / `apsnnapps.cpp` / `apsnnappupdates.cpp` are in and the
USIF `scr`/`sisregistry` sources are out):

* APLIST: `aplapplist.cpp aplapplistitem.cpp aplappinforeader.cpp apsidchecker.cpp`
  `apsiconcaptionoverride.cpp aplappregfinder.cpp`
* APSERV: `APSSERV.CPP APSSES.CPP APSSTD.CPP APSSCAN.CPP APSSTART.CPP`
  `APSRECCACHE.cpp APSRECUTIL.CPP APSCONSTDATA.CPP apsnnapps.cpp apsnnappupdates.cpp`

Both images also compile in the four genuine APMIME translation units
(`oss.FCL.sf.os.ossrv/genericservices/mimerecognitionfw/apmime/`:
`APMFNDR APMREC APMSTD DATASTOR`). Reason below.

Exports are positional from the `.def` the MMP's `DEFFILE` names in EABI form --
`eabi/aplist_legacyu.def` and `eabi/apserv_legacyu.def`. Both are already
Itanium-mangled GCC names, exactly the mangling this toolchain emits, so
def-name -> symbol is the identity and no alias table is needed.

## Import blocks and the 8-DLL cap

The loader accepts at most **16** provider blocks per image
(`variant/qemu_variant.h KE32MaxImportDlls`, enforced by `tools/elf2e32.py` and
`genuine/pack_multi.py`). The MMPs name twelve libraries between them. One
choice keeps both images from carrying a block they do not use:

**APMIME is compiled in, not imported.** It is the only named library small
enough to build outright (4 TUs, linking only euser/efsrv/estor/bafl/ecom).
So `TDataType`, `CApaDataRecognizer`, `CApaScanningDataRecognizer` and
`CTypeStoreManager` are genuine code in both images.

Result: APLIST imports euser, efsrv, fbscli, bafl, apparc, apgrfx, apserv,
estor (8 blocks / 240 slots); APSERV imports euser, efsrv, fbscli, ws32, bafl,
apparc, apfile, apgrfx, aplist, estor (10 blocks / 370 slots). The WS32 block is
genuine: `RWsSession`'s constructor and `Connect()`/`Close()` bind WS322U.DEF
ordinals, so a session can never be reported as open when it is not. The store
block binds genuine ESTOR.DLL ordinals from `eabi/estor3.def` (APLIST x28,
APSERV x39). `APLIST`'s block is what EIKSRV also needs (`eiksrv.mmp` links
`apserv.lib`).

## Substituted components (`imports/`)

No substitution lives outside this directory. Each unit is honest about what it
cannot do:

| unit | absent component | behaviour |
|---|---|---|
| `inc/centralrepository.h`, `cenrep_stub.cpp` | CENREP -- no sources, no server | every access reports `KErrNotFound`, so the icon-caption override layer stays inactive and captions come from the registration files |
| `ecom_stub.cpp` | ECOM (sources exist, ECOM.DLL not built yet) | no plug-in framework: icon engines and data recognisers resolve to nothing (`KErrNotFound`); the change-notification request completes with `KErrNotSupported` |
| `inc/swi/swispubsubdefs.h` | SWI (software install) P&S definitions | placeholder values, flagged as such: nothing publishes that property, so the install monitor never fires |
| `port_shims.cpp` | EUSER gaps | `operator new/delete` arena, `Dll::Tls`/`SetTls`, `E32MissingExportTrap` (panics with the ordinal) |
| `ws32_client_base.cpp` | `MWsClientClass::MWsClientClass()` only -- WS322U.DEF exports no MWsClientClass, and its definition lives in the reference SDK's `w32std.cpp`, which is not in this tree | empty base construction (the session-buffer pointer member stays null); the window-server SESSION itself is bound to genuine WS32, see above |
| `aplist_prefix.h` | -- | `-include`d into every TU: the genuine units assume the reference SDK's header chain had already pulled in `<ecom.h>`/`<s32*.h>`/`<bautils.h>` |

The build asserts that **no** symbol falls through to a generated zero-returning
stub (`obj/<module>_stubs.json` must stay empty); every unresolved symbol is
either bound to a provider's genuine `.def` or answered by a unit above.

## Trapped export slots

A `.def` ordinal is never dropped -- that would shift every later export. Slots
with no possible body keep their ordinal and point at a trap stub
(`push <ordinal>; jmp E32MissingExportTrap`), which panics naming the ordinal:

* `ABSENT` in the genuine `.def` itself: `aplist_legacyu.def`'s eight UIF-only
  `X @ 100..107` slots, and APSERV's legacy placeholders (`CUpdatedAppsList`,
  `CCustomAppInfoData`, `CRecognitionResult`, ...).
* `_ZTI*` typeinfo objects: both images are built `-fno-rtti`, like every other
  genuine image in this port.

`tools/r1_genuine_aplist_test.py` fails if a slot traps without being `ABSENT`
or an RTTI object.

## Known limits (blockers, not bugs)

* **ESTOR is now a genuine provider**, but 59 of its 771 export slots are traps
  (39 non-ABSENT `_ZTI` typeinfo objects under `-fno-rtti` + 20 `ABSENT` def
  entries; `genuine/estor/obj/estor_traps.json`). Its weakcrypto headers
  (`pbe.h`, `pbedata.h`, `pbencryptor.h`) are still declarations-only substitutes
  in `genuine/estor/imports/inc`, and pbe.dll-only virtuals leave
  `KErrNotSupported`, so password-based encryption of the app-list cache is not
  functional. Both images need ESTOR.DLL resident to load.
* **No resident providers yet** for apparc, apfile, apgrfx, bafl, ecom. The
  images carry correct ordinals for them; the loader needs those DLLs built
  (or APLIST/APSERV will refuse to load with "provider ... unavailable").
* **No APSTART.EXE** in this chunk: nothing launches the `!AppListServer` thread
  yet, so APSERV is exercised only through its exports.
* Re-check `provider` residency before any boot work. WS32 is now an import
  provider for APSERV, so `genuine/build/WS32.DLL` (`genuine/wserv`) must be
  resident alongside the others. ECOM still is not (no ECOM.DLL built yet), so
  `ecom_stub.cpp` stays until it is.
