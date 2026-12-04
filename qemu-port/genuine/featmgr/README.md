# FEATMGR.DLL — genuine build

`build_featmgr.py` builds **FEATMGR.DLL** from the unmodified upstream source,
using the port's genuine build pipeline (`tools/genuine_build.py` flags/defines
/`.def` parser, generated casefold include tree, positional genuine EABI export
table, `genuine/pack_multi.py` PE2 packing, `tools/e32read.py` validation). It
follows `genuine/aknpictograph` for the single-DLL shape and `genuine/estor` for
the trap policy a `.def` with reserved ordinals needs.

This is the image the rest of the port has been missing: AVKON.DLL and
AKNPICTOGRAPH.DLL each carry three zero-returning local substitutes for
`FeatureManager::InitializeLibL` / `UnInitializeLib` / `FeatureSupported`
because no genuine FEATMGR existed. Those become real PE2 imports of this DLL,
bound to `featmgru.def` ordinals 1/2/3.

Source of truth — all read-only, never written:

| MMP | repo path | TARGET |
| --- | --- | --- |
| `group/featmgr.mmp` | `upstream-symbian/oss.FCL.sf.os.persistentdata/featuremgmt/featuremgr` | `featmgr.dll`, `TARGETTYPE dll`, `UID 0x1000008D 0x10005A2B`, `VENDORID 0x70000001`, `CAPABILITY All -Tcb`, `LIBRARY euser.lib estor.lib`, exports from `eabi/featmgru.def` |

Seven compiled sources, exactly the MMP's `SOURCE` list and nothing else:
`src/clientdll/{featmgrclient,featmgr,featurecontrol,featmgrtlsdata,featurenotifier,featmgrresourcetester}.cpp`
and `src/shared/featurecmn.cpp`. No source is rewritten, no function is
reimplemented, and no feature answer is pre-baked anywhere in the image.

## Build

```sh
cd qemu-port
python3 genuine/featmgr/build_featmgr.py            # -> genuine/build/FEATMGR.DLL
python3 genuine/featmgr/tests/test_build_contract.py
```

`--compile-only` reports the import/stub split without linking. The build is
deterministic: repeated runs produce a byte-identical image
(`sha256 3e507f4c…b61851c`, 7060 bytes).

## Image identity

```
E32 OK: DLL cpu=x86 entry=0x0 code=6556 data=0 bss=16
  uids: 0x10000079 0x1000008d 0x10005a2b chk=0xb47c33dc
  bases: code=0x00400000 data=0x00500000 heap=4096/1048576 stack=8192
  header: size=156 crc=0x8eb90eb8 flags=0x22000001 dllrefs=2
```

UID1 `KDynamicLibraryUidValue`, UID2/UID3 from the MMP, `KImageDll`, x86, PE2
import format, **two** import blocks (`dllrefs=2`, the MMP's two `LIBRARY`
lines). No `epocstacksize`/`epocheapsize` in the MMP, so the E32 defaults are
kept.

## Exports — 58 positional ordinals (44 compiled, 14 ABSENT)

The E32 export directory is ordinal-by-position, so the table is dense 1..58 and
every slot keeps its def position; a dropped entry would mis-bind every later
ordinal. `obj/featmgr_traps.json` records the trapped set.

Ordinals 37..50 are the upstream `Dummy::Reserved03..Reserved16` reservations,
which `featmgru.def` itself marks `ABSENT`. They are not API: they exist only to
hold their ordinal numbers. Each gets a `push $<its ordinal>; jmp
E32MissingExportTrap` stub, so an exception dump names the slot instead of
executing garbage. Nothing else may be trapped — a def entry that is *not*
`ABSENT` and has no compiled source **stops the build** (see `link_and_pack`).

| ord | def name | |
| --- | --- | --- |
| 1–3 | `FeatureManager::InitializeLibL` / `::UnInitializeLib` / `::FeatureSupported(TInt)` | compiled |
| 4–9 | `TFeatureEntry` ctors (default / `TUid` / flags+`TBitFlagsT<uint,TInt>`) | compiled |
| 10–21 | `RFeatureControl` Add/Set/Enable/Disable/FeatureSupported/FeaturesSupported/ListSupportedFeatures/Open/Close/Connect | compiled |
| 22–23 | `RFeatureControl` ctor | compiled |
| 24–31 | `CFeatureNotifier` NewL/NotifyRequest/NotifyCancel/NotifyCancelAll/dtors | compiled |
| 32–34 | `TFeatureEntry::FeatureUid/FeatureData/FeatureFlags` | compiled |
| 35–36 | `CFeatureNotifier::CountAllocCells/NumberOfNotifyFeatures` | compiled |
| **37–50** | `Dummy::Reserved03..Reserved16` | **ABSENT → trapped** |
| 51 | `RFeatureControl::DeleteFeature(TUid)` | compiled |
| 52–53 | `RFeatureControl::SWIEnd/SWIStart` | compiled |
| 54 | `GetClientCount()` | compiled |
| 55–58 | `TFeatMgrResourceTester` SetHeapFailure/Mark/Check/Count | compiled |

`ordinal 1..3` are the three the port needs; the contract test asserts each
target is the compiled `FUNC` symbol at exactly that code offset.

## Imports — 59 slots, 2 PE2 provider blocks, 0 stubs

`obj/featmgr_imports.json` is the full manifest (symbol, provider, ordinal).

**euser** — 52 slots, bound from the genuine `kernelhwsrv/kernel/eka/bx86gcc/euseru.def`
(the staged prebuilt `qemu-port/EUSER.DLL` exposes exactly its 2503 ordinals,
which is what makes ordinal binding authoritative):

| ord | symbol | why |
| --- | --- | --- |
| 46,47,48,50,59,2169 | `RArrayBase` Close/Reset/Append/Remove/ctor/DoReserve | `RArray<TUid>`, `RArray<TFeatureEntry>` |
| 120 | `RHandleBase::Close` | session teardown |
| 203,205,207,208 | `CleanupStack` PopAndDestroy/Pop/PushL(TCleanupItem)/PushL(CBase*) | leaving paths |
| 211 | `RSessionBase::CreateSession` | **the connection to FEATMGRSERVER** |
| 1547,1548 | `RSessionBase::DoSendReceive` (±`TRequestStatus`) | sync + async IPCs |
| 424 | `CActiveScheduler::Add` | notifier active object |
| 593,649,650 | `User::LeaveIfError` / `::Leave` / `::Panic` | genuine error paths |
| 604 | `User::WaitForRequest` | notifier wait |
| 644,651,654 | `User::Free` / `::AllocL` / `::AllocZL` | port `operator delete`, `new(ELeave)` |
| 2123,2126 | `CBase::Extension_` / `::~CBase` | `CBase` layout |
| 744,816,819,891,894 | `TDes8::Copy`, `TPtr8` ctors, `HBufC8::Des`/`NewLC` | IPC descriptors |
| 2190,2191 | `TTrap::Trap` / `::UnTrap` | genuine leave handling |
| 2128,1088,1090,1091,1094 | `CActive` Extension_/Cancel/SetActive/ctor/dtor | notifier |
| **1232,1237** | `UserSvr::DllTls(int)` / `UserSvr::DllSetTls(int,TAny*)` | genuine TLS mechanism behind `Dll::Tls`/`SetTls` |
| 1246,1253 | `CBufBase::ResizeL`, `CBufFlat::NewL` | session buffers |
| 1320,1325,1326,1348,1355,1842,1852 | `RProcess` Kill/Create/Resume/Rendezvous/ExitType, `TUidType` ctor, `TVersion` ctor | `StartServer()` launches `FEATMGRSERVER.EXE` |
| 1473,1507,1509,1510,2109 | `TBufBase` ctor, `TDesC8::Mid`, `RArrayBase` At/Find/Count | IPC marshalling |

**estor** — 7 slots, from the genuine `persistentstorage/store/eabi/estor3.def`
(`estor.lib` in the MMP; `genuine/build/ESTOR.DLL` is resident): ordinals
101,112 (`RReadStream::ReadUint32LE`/`Release`), 167,168,178
(`RWriteStream::WriteUint32LE`/`Close`/`CommitL`), 255
(`RBufReadStream` ctor), 327 (`RBufWriteStream` ctor).

Every import's ordinal is asserted to be that symbol's genuine def ordinal and
not `ABSENT`; no symbol is both imported and exported.

## Port glue (this chunk's only non-upstream code)

`imports/port_shims.cpp`, two things, each named with what is missing:

- **Global `operator delete`.** Genuine `EUSER.DLL` exports no operator
  new/delete, so the freeing deletes for `CFeatMgrTlsData` /
  `TFeatMgrResourceTester` / `TFeatureEntry` arrays have no provider. Allocation
  needs no shim: genuine `new (ELeave)` already compiles to `User::AllocZL`
  (EUSER 654), so the deletes call `User::Free` (EUSER 644), its genuine
  counterpart.
- **`Dll::{Tls,SetTls}`.** Genuine `kernelhwsrv/kernel/eka/euser/epoc/up_dll_tls.cpp`
  keys the slot on `MODULE_HANDLE`, the loaded module's image address. EUSER's
  x86-GCC export list exports only the `UserSvr::Dll*Tls` primitives, and a
  statically-linked PE2 image here has no module handle — so the wrappers bind
  the genuine primitives and key on this image's own UID3 (`0x10005A2B`), the
  same recipe as `genuine/wserv/imports/port_shims.cpp`. The key must be
  per-image: `DThread::SetTls` (`kernel/eka/kernel/sthread.cpp:1246`) stores into
  `RArray<STls>` whose signed key is `STls::iHandle`, so only one slot can exist
  per handle value per thread. ECOM keys on 0 and WS32 on `0x10003B21`; FEATMGR
  on `0x10005A2B` collides with neither.

`link_dll_featmgr.ld` discards `.init_array`/`.ctors` like
`aknpictograph`/`estor`: this port has no crt to run them and the PE2 image has
no section for them.

## Behaviour, and why it fails closed

This DLL is a **client**. `RFeatMgrClient::Connect`
(`featmgrclient.cpp`) does `CreateSession(KServerProcessName, …)` and, on
`KErrNotFound`/`KErrServerTerminated`, `StartServer()` — launching
`FEATMGRSERVER.EXE` through `RProcess::Create` (import 1325).
`FeatureManager::FeatureSupported(TInt)` then returns
`TlsData()->FeatureSupported(feature) > 0`, and `TlsData()` panics with
`ELibNotInitialized` if `InitializeLibL()` was never called — both genuine.

So while the server is absent, every feature query fails closed: an `EFalse`
answer, no invented feature ids, no default-say-yes table, no ROM feature list
baked into the image, and no fabricated export. The contract test proves the
answer comes from real state rather than a constant by walking
`FeatureSupported → FeatureManager::TlsData → Dll::Tls → UserSvr::DllTls`.

## Blockers / not done here

1. **FEATMGRSERVER.EXE is not built.** `group/featmgrserver.mmp` exists
   (`TARGET featmgrserver.exe`, `TARGETTYPE exe`, `UID 0x10205054 0x10205054`,
   `LIBRARY efsrv.lib estor.lib euser.lib ecom.lib bafl.lib`) with its sources
   under `src/serverexe` + `src/shared`, and `group/featmgr.iby` stages
   `featmgrserver.exe` next to `featmgr.dll` in `z:\sys\bin`. Until it is built
   and resident, `FeatureSupported()` returns `EFalse` for every id, so
   AKNPICTOGRAPH will still draw nothing and the AVKON call sites still see
   "unsupported". It is a separate image with five provider libraries, so the
   fix is another build of its own, not a change here.
2. **The server needs two more images and feature data.** The same `.iby` also
   stages `featdiscovery.dll` (an ECOM plugin, `group/featdiscovery.mmp`,
   `src/featdiscovery`) and `backup_registration.xml` into
   `PRIVATE\10205054\`. Genuine answers ultimately come from the feature
   registry / `.dat` files that `featureregistry` and `tools/datfilehelpers`
   produce; the client only queries, and none of those are built or staged here.
3. **Not staged.** This chunk writes only the build artifacts under
   `genuine/featmgr/obj/` and `genuine/build/FEATMGR.DLL`. No manifest, `.iby`,
   `z:\sys\bin` image or disk layout was touched — that is another agent's
   directory.
4. **AKNPICTOGRAPH.DLL / AVKON.DLL not rebuilt.** Their three FEATMGR
   substitutes disappear only when their owners re-run their builds now that
   `genuine/build/FEATMGR.DLL` is resident (their provider resolution looks for
   exactly this path). This chunk deliberately did not write into
   `genuine/aknpictograph/` or `genuine/avkon/`.
5. **Runtime binding not exercised.** No QEMU run here, so the image is
   validated statically (`tools/e32read.py` + the contract test), not by loading
   it on the guest.
6. **`Dll::Tls` key is a port stand-in, not a loader-provided handle.** Correct
   for one loaded instance per process (the only configuration this DLL is used
   in) and collision-free against the other ported images, but it is the one
   place where the genuine `MODULE_HANDLE` cannot be reproduced.

## Build contract test

`tests/test_build_contract.py` asserts, against the built image: the exact
UIDs/checksum/CRC/type/CPU/PE2 format/2 provider refs; the 58 positional
ordinals equal to `featmgru.def`'s dense 1..58, each implemented target equal to
its def name's ELF `FUNC` offset; that ordinals 1/2/3 are the compiled
`FeatureManager` entry points with real bodies; that exactly the def's
`ABSENT` ordinals 37..50 are trapped and that each trap stub pushes its own
ordinal and jumps the trap target; that both import blocks name the resident
`euser`/`estor` images and every IAT word equals that symbol's genuine def
ordinal and none is `ABSENT`; that no symbol is both imported and exported; and
that `obj/featmgr_stubs.json` is empty and the
`FeatureSupported → TlsData → Dll::Tls → UserSvr::DllTls` chain exists, so the
feature answer is read from genuine state.
