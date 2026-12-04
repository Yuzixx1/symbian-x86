# AKNPICTOGRAPH.DLL — genuine build

`build_aknpictograph.py` builds **AKNPICTOGRAPH.DLL** from the unmodified
upstream source, using the port's genuine build pipeline
(`tools/genuine_build.py` flags/defines/`.def` parser, generated casefold
include tree, positional genuine EABI export table, `genuine/pack_multi.py`
PE2 packing, `tools/e32read.py` validation).

Source of truth — all read-only, never written:

| MMP | repo path | TARGET |
| --- | --- | --- |
| `group/AknPictograph.mmp` | `upstream-symbian/oss.FCL.sf.mw.uiresources/pictographs/AknPictograph` | `AknPictograph.dll`, `TARGETTYPE dll`, `UID 0x1000008D 0x10207364`, `SOURCEPATH ../src`, one `SOURCE`, `LIBRARY EUSER.LIB FEATMGR.LIB`, exports from `EABI/AknPictographU.DEF` |

The single compiled source is `src/AknPictographInterface.cpp`. Nothing in
this chunk reimplements pictograph behaviour: `NewL` asks FEATMGR whether the
device supports pictographs and, if it does, loads the polymorphic
`AknPictographImpl.dll` from `z:\sys\bin` and calls its ordinal 1 factory
(`EABI/AknPictographImplU.DEF`).

## Build

```sh
cd qemu-port
python3 genuine/aknpictograph/build_aknpictograph.py     # -> genuine/build/AKNPICTOGRAPH.DLL
python3 genuine/aknpictograph/tests/test_build_contract.py
```

`--compile-only` reports the import/stub split without linking. The build is
deterministic: repeated runs produce a byte-identical image.

## Image identity

```
E32 OK: DLL cpu=x86 entry=0x0 code=504 data=0 bss=0
  uids: 0x10000079 0x1000008d 0x10207364 chk=0x08020a4c
  bases: code=0x00400000 data=0x00500000 heap=4096/1048576 stack=8192
  header: size=156 crc=0x5147fcd1 flags=0x22000001 dllrefs=1
```

UID1 `KDynamicLibraryUidValue`, UID2/UID3 from the MMP, `KImageDll`, x86, PE2
import format, one import block, no epocstacksize/epocheapsize in the MMP so
the E32 defaults are kept.

## Exports (1, genuine, from `EABI/AknPictographU.DEF`)

| ord | Itanium name | source |
| --- | --- | --- |
| 1 | `_ZN23CAknPictographInterface4NewLER11CCoeControlR30MAknPictographAnimatorCallBack` | `CAknPictographInterface::NewL(CCoeControl&, MAknPictographAnimatorCallBack&)` — compiled from `AknPictographInterface.cpp` |

This chunk has **no trap policy and no stub exports**: the build stops if a
`.def` entry has no compiled source, so an ordinal can never be filled with
something that merely looks genuine. The contract test additionally proves the
export target is the ELF `FUNC` symbol of `NewL` at exactly that code offset.

## Imports

One PE2 import block naming the resident EUSER image, ten slots bound from the
genuine `kernelhwsrv/kernel/eka/bx86gcc/euseru.def` ordinals (2503 declared
ordinals; the staged prebuilt `qemu-port/EUSER.DLL` exposes exactly 2503
exports, which is what makes ordinal binding authoritative):

| ord | symbol | why |
| --- | --- | --- |
| 205 | `CleanupStack::Pop()` | `NewL` |
| 208 | `CleanupStack::PushL(CBase*)` | `NewL` |
| 593 | `User::LeaveIfError(int)` | `ConstructL` |
| 644 | `User::Free(void*)` | port `operator delete` (see glue) |
| 654 | `User::AllocZL(int)` | genuine `new (ELeave)` |
| 2123 | `CBase::Extension_(unsigned int, void*&, void*)` | `CBase` layout |
| 2126 | `CBase::~CBase()` | destructor |
| 1308 | `RLibrary::Load(const TDesC16&, const TDesC16&)` | loads `AknPictographImpl.dll` |
| 1311 | `RLibrary::Close()` | destructor |
| 1838 | `RLibrary::Lookup(int) const` | binds the Impl factory |

FEATMGR (`upstream-symbian/oss.FCL.sf.os.persistentdata/featuremgmt/featuremgr/eabi/featmgru.def`,
ordinals 1/2/3 for `FeatureManager::InitializeLibL`, `::UnInitializeLib`,
`::FeatureSupported(int)`) is bound the same way **only when a genuine
FEATMGR.DLL is resident in `genuine/build/`** — verified working by dry-run.
No such image exists in the workspace today, so those three imports fall back
to zero-returning port stubs recorded in `obj/aknpictograph_stubs.json`.

## Port glue (this chunk's only non-upstream code)

- `imports/port_shims.cpp` — `operator delete`, because the genuine EUSER.DLL
  exports no operator new/delete. Allocation needs no shim: genuine
  `new (ELeave)` already calls `User::AllocZL` (EUSER 654), so the deletes call
  `User::Free` (EUSER 644), its genuine counterpart. Nothing is leaked and no
  allocator is invented.
- `imports/inc/bldvariant.hrh` + `aknpictograph_prefix.h` — the device build
  provides `epoc32/include/bldvariant.hrh` (variant feature ids); this
  workspace does not, so a substitute declares `KFeatureIdJapanesePicto` with
  the **genuine** id 1079 (the value upstream
  `oss.FCL.sf.os.textandloc/charconvfw/charconvplugins/src/shared/PictographObserver.h`
  carries as its fallback), force-included where the device build would have
  put it.
- `imports/aknpictograph_stubs.S` — generated; the three FEATMGR fallbacks.

## Behaviour while FEATMGR is absent

Fail closed, in the honest direction: `FeatureSupported()` returns `EFalse`,
so `NewL` returns `NULL` and no pictograph is ever drawn. No pictograph data
is fabricated and no export is faked. Note also that AVKON.DLL in this port
already carries the same zero-returning FEATMGR substitute, so the whole port
is consistently "pictographs unsupported" until genuine FEATMGR lands.

## Blockers / not done here

1. **FEATMGR.DLL is not built or staged.** The genuine sources *are* in the
   workspace (`persistentdata/featuremgmt/featuremgr/src/clientdll`, MMP
   `group/featmgr.mmp`, uid3 `0x10005A2B`, `LIBRARY euser estor`), so this is
   a missing provider image, not missing source. Build it the same way as this
   chunk, drop it in `genuine/build/`, re-run this build, and the three stubs
   disappear: the imports become a real `featmgr.dll` PE2 block bound to
   ordinals 1/2/3.
2. **AknPictographImpl.DLL is not built.** `NewL` will `RLibrary::Load` it and
   leave (`KErrNotFound`) if it is absent — genuine fail-closed behaviour.
   Its sources and `.mbm` bitmaps are present
   (`pictographs/AknPictograph/{src,generated}`, `group/AknPictographImpl.mmp`,
   `LIBRARY FBSCLI CONE ACTIVITYMANAGER EUSER GDI BITGDI`); it is a separate
   `.def`, a separate image, and out of this chunk's scope.
3. **Not staged.** This chunk writes only the build artifact
   `genuine/build/AKNPICTOGRAPH.DLL`; no manifest or disk staging was touched
   (another agent owns that).
4. **Runtime binding not exercised.** This task does not run QEMU, so the image
   is validated statically (`tools/e32read.py` + the contract test), not by
   loading it on the guest.

## Build contract test

`tests/test_build_contract.py` asserts, against the built image: the exact
UIDs/type/CPU/CRC, the one genuine export and that its target is the compiled
`NewL` FUNC (not a stub), the single `euser{000a0000}[100039e5].dll` import
block with those ten ordinals present in the IAT in order and none of them
`ABSENT` in the def, the 2503-ordinal provenance tie with the staged
EUSER.DLL, and that the FEATMGR fallback is exactly the three genuine
`featmgru.def` imports and is never exported.
