# Genuine ECOM plug-in framework: ECOM.DLL and ECOMSERVER.E32

The plug-in framework (ECom) built as **PE2 E32 images from the unmodified
upstream sources** named by its real MMPs, in
`upstream-symbian/oss.FCL.sf.os.ossrv/lowlevellibsandfws/pluginfw/`.

| output | sources (read-only) | MMP | exports | UID2/UID3 |
| --- | --- | --- | --- | --- |
| `genuine/build/ECOM.DLL` | `Framework/frame` (7: EComSession, ImplementationInformation, UnloadPolicy, LoadManager, EComEntry, TlsData, EcomPatchData) | `MMPFiles/ECom.mmp` | `eabi/EComu.def` (39, positional) | `0x1000008D`/`0x10009D8E` |
| `genuine/build/ECOMSERVER.E32` | `Framework/frame` (22) + BSUL `ccacheddriveinfo.cpp` + domainmgr `domaincli.cpp` | `MMPFiles/EComServer.mmp` | none (the loader rejects exports on a non-DLL image, `variant/e32load.cpp:407`) | `0x1000008D`/`0x10009D8F` |

`kernelhwsrv/` and the `upstream-symbian/` clones are **never written**; the
test asserts that (`git status` on both trees must stay clean). Generated files
land in `genuine/ecom/{inc,obj}/` (git-ignored) or `genuine/build/`.

```bash
python3 genuine/ecom/build_ecom.py                  # both images
python3 genuine/ecom/build_ecom.py --module ecom --compile-only
python3 tools/r1_genuine_ecom_test.py               # build + verify (no QEMU)
python3 tools/r1_genuine_ecom_test.py --no-build    # verify existing images
```

Rebuilds are byte-identical (verified by md5 over two runs).

## Why the export ordinals matter

`commonuisupport/uikon/group/eiksrv.mmp` lists `ecom.lib`, so UIKON binds
`REComSession::OpenL`, `CreateImplementationL`, `ListImplementationsL`,
`DestroyedImplementation`, the `CImplementationInformation` accessors and
`TEComResolverParams` **by ordinal**. `eabi/EComu.def` is that ordinal list, and
`tools/r1_genuine_ecom_test.py` verifies it positionally: slot *n-1* of the
export directory must hold the address of the symbol def line *n* names. A
dropped or reordered entry fails the test (checked by swapping two slots in a
copy of the image: both slots are reported).

## What is genuine, what is port glue

Compiled genuine and unmodified: **every** MMP-listed source for both images, the
`<ecom/...>` public headers (`Framework/inc` -> `inc/ecom/`), and the two library
sources that `EComServer.mmp` links whose code is in this tree -- BSUL's
`ccacheddriveinfo.cpp` (`bsul.lib`) and domainmgr's `domaincli.cpp`
(`domaincli.lib`). `EComServerStart.cpp` provides `E32Main`; `port_entry.cpp` is
the one-line `app_main` trampoline this port's loader enters through.

`imports/` supplies what the tree genuinely lacks:

* **headers** (declarations only): BAFL (`barsc2.h`, `barsread2.h`, `bautils.h`,
  `bacntf.h`, `baspi.h`, `babackup.h`, `babitflags.h`, ...), `<startup.hrh>`,
  `<startupdomaindefs.h>` and `ecom_prefix.h` (`TBitFlags32`). `sacls*.h` and
  `bsul/` are symlinks into the trees that really carry those headers, made by
  the build script. The genuine store headers (`s32*.h`) now come from the
  read-only store `INC/` through `build_include_tree`'s `CASEFOLD_DIRS["store"]`;
  the old substitute `s32*.h`/`estor.h` headers are retired.
* **real bodies where the piece is a plain algorithm**: `port_shims.cpp`
  (allocator operators, `Dll::Tls` over the genuine `UserSvr::DllTls`) and
  `ecompatchdata.cpp` (`KListImplBufferSize = 2048`, the default documented in
  `Group/ecompatchconstants.hby`). The former `stream_shims.cpp` /
  `file_streams.cpp` substitutes are retired: stream/store calls now bind
  **ESTOR.DLL** ordinals from `eabi/estor3.def` as real PE2 imports (ECOM x15,
  ECOMSERVER x24), checked by the test.
* **announced stubs** for BAFL only: `CResourceFile`/`RResourceReader`'s open
  path and `RResourceArchive::NextL` (no `.rsc`/SPI parser exists in this tree),
  `CBaBackupSessionWrapper` and `BaflUtils`. They leave with
  `KErrNotSupported` instead of returning empty data, so a disk plug-in scan
  fails loudly rather than pretending a plug-in declares nothing.
  `obj/<module>_stubs.json` records them and the test fails on any new one.

## What is not proven yet

Neither image is loaded at boot yet: there is no plug-in directory structure on
the disk images and nothing calls `REComSession` from the boot path. What is
proven here is the build contract -- frame, positional ordinals, PE2 imports,
provenance -- which is what `eiksrv.mmp`'s `ecom.lib` link needs.

Two stand-ins are worth naming because they are *choices*, not ports of a
source: the `KBaseServicesDomain3`/`KSM2OSServicesDomain3` domain ids (no file in
the tree carries them; see `imports/inc/startupdomaindefs.h`) and `Dll` TLS
using slot 0 (this port's loader passes no TLS index; see
`imports/port_shims.cpp`).

## Remaining gaps in the genuine provider chain

ESTOR.DLL is now a genuine provider, but it is not a complete reference build:

* 59 of its 771 export slots are traps (39 non-ABSENT `_ZTI` typeinfo objects
  the freestanding `-fno-rtti` build cannot emit, plus 20 `ABSENT` def entries).
  Calling one panics with its ordinal; see `genuine/estor/obj/estor_traps.json`.
* The weakcrypto headers (`pbe.h`, `pbedata.h`, `pbencryptor.h`) are absent from
  this workspace. `genuine/estor/imports/inc` supplies declarations only and
  pbe.dll-only virtuals leave `KErrNotSupported`, so password-based encryption
  paths are not functional (see `genuine/estor/README.md`).

Both images need ESTOR.DLL resident to load: their IATs name it as a provider.
