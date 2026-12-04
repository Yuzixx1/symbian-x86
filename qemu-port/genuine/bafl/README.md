# genuine/bafl -- the GENUINE BAFL.DLL (system services & utilities)

Builds the real Symbian app-utils library as a PE2 E32 DLL:

    python3 genuine/bafl/build_bafl.py        # from qemu-port/
    python3 tools/r1_genuine_bafl_test.py     # end-to-end validation
    python3 tools/r1_genuine_bafl_test.py --no-build

Source (READ-ONLY): `upstream-symbian/oss.FCL.sf.os.ossrv/
lowlevellibsandfws/apputils`, exactly the files BAFL.MMP names:

  BAFL.MMP: babackup.cpp BACELL.CPP BACLINE.CPP BACLIPB.CPP BACNTF.CPP
            BADESCA.CPP BAFINDF.CPP BAMATCH.CPP BANAMEDPLUGINS.CPP
            BARSREAD.CPP BARSC.CPP BASCHED.CPP BASSND.CPP BAUTILS.CPP
            BADICTIONARYCOMPRESSION.CPP StringPoolAPI.cpp
            StringPoolImplementation.cpp stringlogger.cpp BaRscImpl.cpp
            BaAssert.cpp BaRsc2.cpp BaRsRead2.cpp BaRsReadImpl.cpp BaSPI.cpp
            BaArchiveImpl.cpp BaSsndStore.cpp
  target bafl.dll, UID 0x1000008D/0x10003A0F, exports eabi/BAFLu.def (475,
  positional)

Plus one genuine source the MMP pulls in through estor.lib: the Standard
Compression Scheme for Unicode (`persistentstorage/store/USTRM/US_UCMP.CPP`,
the TUnicodeExpander/TUnicodeCompressor that BaRscImpl.cpp's
DecompressUnicodeL uses to read compressed-unicode .rsc resources).  This
follows the ecom build's precedent of compiling a linked library's genuine
source into the image when the library itself is not in the tree
(ccacheddriveinfo.cpp, domaincli).

Output: `genuine/build/BAFL.DLL` -- 475 exports (442 implemented, 33
trapped), 246 PE2 imports from euser/efsrv/hal.  Rebuilds are
byte-identical.  This replaces the link-only bafl substitutes compiled INTO
other images (`genuine/ecom/imports/bafl_stub.cpp`); wiring BAFL.DLL in as
an external provider for ECOM/UIKON (drop the stub, add a `bafl` provider
block) belongs to those owners -- nothing outside genuine/bafl/ and
tools/r1_genuine_bafl_test.py is touched.

## Why the export ordinals matter

UIKON/EIKSRV and ECOM bind BaflUtils, RResourceFile, CDesCArray and friends
**by ordinal** (e.g. `bafl.lib` in uikon group MMPs).  `eabi/BAFLu.def` is
that ordinal list and `tools/r1_genuine_bafl_test.py` verifies it
positionally: slot *n-1* of the export directory must hold the address of
the symbol def line *n* names.  33 slots are trap stubs (`push <ord>; jmp
E32MissingExportTrap`): 32 typeinfo/vtable objects (built with -fno-rtti, as
in every genuine image here) and one stale .def entry,
`CBaBackupSessionWrapper::CloseServer` (the current babackup.h no longer
declares it).  Trapping preserves every later ordinal; calling one panics
with its .def ordinal.  `obj/bafl_traps.json` records exactly which slots
are trapped; the test verifies each trap pushes its own ordinal.

## What is genuine, what is port glue

Compiled genuine and unmodified: every MMP-listed source, the `<bafl/...>`
public headers (apputils/inc), and US_UCMP.CPP.

`imports/` supplies what the tree genuinely lacks:

* **headers** (declarations only): the ESTOR stream family
  (`s32strm.h`, `s32std.h`, `s32file.h`, `s32mem.h`, `s32stor.h`) and the
  MMF `TMdaPriorityPreference` enum (`mmf/common/mmfbase.h`) -- neither
  component is in this tree.  `s32ucmp.h` is a symlink to the GENUINE
  store header (`persistentstorage/store/INC/S32UCMP.H`), made by the build
  script.
* **one real body where the piece is a plain algorithm**: the genuine
  US_UCMP.CPP unicode expander (see above).
* **announced stubs** for estor only (stream transfers, `CStreamDictionary`,
  `CDirectFileStore` -- so CClipboard's open path leaves KErrNotSupported
  instead of returning empty data).  They leave with
  KErrNotSupported so callers fail loudly rather than pretend success.
  The CENTRALREPO stub (`imports/centralrepository_stub.cpp`) is RETIRED:
  the genuine CENTRALREPOSITORY.DLL (genuine/centralrepo/build_centralrepo.py)
  is a PE2 provider and `CRepository` calls are real import slots -- see
  below.
  `port_shims.cpp` is the standard allocator/E32MissingExportTrap/Dll::Tls
  glue every genuine image here carries.

Imports a genuine provider in this tree exports are real PE2 import slots:
euser (bx86gcc/euseru.def), efsrv (fileserver/eabi/efsrvu.def),
centralrepository (centralrepository/eabi/CENTRALREPOSITORYU.def -- the
genuine CENTRALREPOSITORY.DLL client, retired
`imports/centralrepository_stub.cpp`: CBaSsndStore's `CRepository` calls
bind 9 ordinals, 40 StartTransaction / 39 CommitTransaction /
79 CleanupCancelTransactionPushL / 6 Get(TDes8) / 10 Set(TDesC8) /
14 NewL / 15 FindL / 19 Create / 24 FindEqL, all implemented by the genuine
client -- the only cenrep methods trapped there, CreateSemaphore and
TransactionState, are not in that set) and hal
(`genuine/hal/hal_halu.def` -- its export names are ordinal tokens with the
genuine MSVC-mangled name in the comment, so build_bafl.py's HAL_IMPORTS
maps the one HAL entry point BAFL calls, `HAL::Get`, to hal_ord1; the test
re-checks that mapping).

## Ordinal 372: AKNSKINSRV's import, why it stays trapped

`eabi/BAFLu.DEF` line 373: `_ZTI24MBackupOperationObserver @ 372 NONAME ;
#<TI>#` -- the RTTI typeinfo object for M-class `MBackupOperationObserver`
(genuine header `inc/babackup.h`).  There is no source to compile: it is
compiler-emitted data, and a genuine object would need a real
`vtable for __cxxabiv1::__class_type_info` with its virtuals (libsupc++,
absent from the tree; BAFL builds -fno-rtti by convention).  Emitting those
bodies would be inventing libsupc++ behaviour, so the slot stays trapped.

Reachability, from read-only call sites: AKNSKINSRV.DLL (built -frtti,
`genuine/aknskinsrv/build_aknskinsrv.py` extra_flags) references the symbol
exactly once -- a data relocation at offset 0x18 of `_ZTI17CAknsSrvSettings`
(the `__vmi_class_type_info` base-typeinfo pointer list), because
`CAknsSrvSettings` derives from `MBackupOperationObserver`
(`oss.FCL.sf.mw.uiresources/skins/AknSkins/srvinc/AknsSrvSettings.h:85-86`).
No `dynamic_cast`/`typeid` exists anywhere in AknSkins srvsrc/srvinc, so
nothing ever calls through that data slot; the trap fires only on a call.
Even a hypothetical RTTI traversal would first dispatch through
aknskinsrv's own zero-returning `_ZTVN10__cxxabiv1*` stubs
(`obj/aknskinsrv_stubs.json`), not through BAFL's slot.  Fail-closed
disposition: trap retained, positional ordinals preserved.

## What is not proven yet

BAFL.DLL is not loaded at boot and no provider block names it yet, so
nothing binds against it at runtime.  What is proven here is the build
contract -- genuine .rsc parsing sources (RResourceFile/BaRsRead*/BARSC/
BaRsc2), genuine BaflUtils, positional ordinals, PE2 imports, provenance --
which is what the ecom/uikon owners need to retire `bafl_stub.cpp`.

The cenrep wiring is build-side only: at runtime the landed N-DLL loader
(variant/e32load.cpp, owned by variant/) must have CENTRALREPOSITORY.DLL
resident (and CENTRALREPOSITORYSRV.E32 running) for CBaSsndStore's
`CRepository::NewL` to connect; whether variant/ ships the cenrep pair in
the boot ROM is that owner's call.

If the genuine ESTOR build (genuine/estor/) lands as a resident provider,
the estor stub in imports/ can be dropped and the imports re-pointed at the
`estor` provider by adding it to PROVIDER_DEFS.
