# AKNPICTOGRAPHIMPL.DLL — genuine build

`build_aknpictographimpl.py` builds **AKNPICTOGRAPHIMPL.DLL**, the polymorphic
pictograph implementation DLL that `AKNPICTOGRAPH.DLL` loads from
`z:\sys\bin` and calls at ordinal 1, from the unmodified upstream sources,
using the port's genuine build pipeline (`tools/genuine_build.py`
flags/defines/`.def` parser, generated casefold include tree, positional
genuine EABI export table, `genuine/pack_multi.py` PE2 packing with one import
block per provider, `tools/e32read.py` validation).

Source of truth — all read-only, never written:

| MMP | repo path | TARGET |
| --- | --- | --- |
| `group/AknPictographImpl.mmp` | `upstream-symbian/oss.FCL.sf.mw.uiresources/pictographs/AknPictograph` | `AknPictographImpl.dll`, `TARGETTYPE DLL`, `UID 0x101F8611 0x00000000`, `SOURCEPATH ../src`, seven `SOURCE`s, `LIBRARY FBSCLI CONE ACTIVITYMANAGER EUSER GDI BITGDI`, exports from `EABI/AknPictographImplU.DEF` |

Compiled, unchanged: `AknPictographFactory.cpp`, `AknPictographDrawer.cpp`,
`AknPictographAnimator.cpp`, `AknPictographPanic.cpp`,
`AknStaticPictographDefKey.cpp`, `AknAnimatedPictographDefKey.cpp`,
`AknPictographExport.cpp`.

## Build

```sh
cd qemu-port
python3 genuine/aknpictographimpl/build_aknpictographimpl.py     # -> genuine/build/AKNPICTOGRAPHIMPL.DLL
python3 genuine/aknpictographimpl/tests/test_build_contract.py   # contract, exit 0 = PASS
```

`--compile-only` reports the import/stub split without linking. The build is
deterministic: repeated runs produce a byte-identical image
(`md5 d02ac95f5b3ebab2148f5e46837dcaf7`, 29708 bytes).

`inc/` (generated casefold include tree, symlinks only), `obj/` and the
image in `genuine/build/` are build outputs; only the script, link script,
glue and test are sources.

## Image identity

```
E32 OK: DLL cpu=x86 entry=0x0 code=27480 data=0 bss=0
  uids: 0x10000079 0x101f8611 0x00000000 chk=0xbd980f3f
  bases: code=0x00400000 data=0x00500000 heap=4096/1048576 stack=8192
  header: size=156 crc=0x5b8f1be5 flags=0x22000001 dllrefs=5
```

UID1 `KDynamicLibraryUidValue`, UID2/UID3 from the MMP's `UID` line, `KImageDll`,
x86, PE2 import format, five import blocks, no `epocstacksize`/`epocheapsize` in
the MMP so the E32 defaults are kept. Empty data and bss: everything in this
image is code plus the import table.

## Export (1, genuine, from `EABI/AknPictographImplU.DEF`)

| ord | Itanium name | source |
| --- | --- | --- |
| 1 | `_Z32PictographDrawerFactoryFunctionLR30MAknPictographAnimatorCallBack` | `PictographDrawerFactoryFunctionL(MAknPictographAnimatorCallBack&)` — `AknPictographExport.cpp`, returns `CAknPictographDrawer::NewL` |

That is the slot `AknPictographInterface.cpp` in the companion DLL reaches with
`iLib.Lookup(1)`. **No trap policy and no stub exports**: the build stops if a
`.def` entry has no compiled source, so an ordinal can never be filled with
something that merely looks genuine; the contract test proves the export target
is the ELF `FUNC` symbol of that function at exactly that code offset, and a
scratch-`.def` run proves the refusal fires.

## Imports

66 PE2 slots in five blocks, each bound from the genuine EABI `.def` ordinal of
a provider whose genuine image is resident in `genuine/build/`:

| block | provider image | def | slots |
| --- | --- | --- | --- |
| `euser{000a0000}[100039e5].dll` | `qemu-port/EUSER.DLL` (prebuilt, always resident) | `kernelhwsrv/kernel/eka/bx86gcc/euseru.def` | 44 |
| `fbscli.dll` | `FBSCLI.DLL` | `fbs/fontandbitmapserver/eabi/FBSCLI2U.DEF` | 3 |
| `cone.dll` | `CONE.DLL` | `classicui/.../cone/eabi/CONEU.DEF` | 11 |
| `gdi.dll` | `GDI.DLL` | `graphicsdeviceinterface/gdi/eabi/GDI2U.def` | 6 |
| `bitgdi.dll` | `BITGDI.DLL` | `graphicsdeviceinterface/bitgdi/eabi/BITGDI2U.DEF` | 2 |

<details>
<summary>Slots in IAT order</summary>

| # | provider | ord | symbol |
| --- | --- | --- | --- |
| 1 | euser | @85 | `_ZN10TBufBase16C2Ei` |
| 2 | euser | @202 | `_ZN12CleanupStack13PopAndDestroyEi` |
| 3 | euser | @203 | `_ZN12CleanupStack13PopAndDestroyEv` |
| 4 | euser | @204 | `_ZN12CleanupStack3PopEi` |
| 5 | euser | @205 | `_ZN12CleanupStack3PopEv` |
| 6 | euser | @207 | `_ZN12CleanupStack5PushLE12TCleanupItem` |
| 7 | euser | @208 | `_ZN12CleanupStack5PushLEP5CBase` |
| 8 | euser | @468 | `_ZN17RPointerArrayBase16HeapSortUnsignedEv` |
| 9 | euser | @469 | `_ZN17RPointerArrayBase17InsertIsqUnsignedEji` |
| 10 | euser | @470 | `_ZN17RPointerArrayBase5CloseEv` |
| 11 | euser | @471 | `_ZN17RPointerArrayBase5ResetEv` |
| 12 | euser | @472 | `_ZN17RPointerArrayBase6AppendEPKv` |
| 13 | euser | @474 | `_ZN17RPointerArrayBase6RemoveEi` |
| 14 | euser | @483 | `_ZN17RPointerArrayBaseC2Ei` |
| 15 | euser | @573 | `_ZN4TKeyC2Ei14TKeyCmpNumeric` |
| 16 | euser | @591 | `_ZN4User12BinarySearchEiRK4TKeyRi` |
| 17 | euser | @593 | `_ZN4User12LeaveIfErrorEi` |
| 18 | euser | @644 | `_ZN4User4FreeEPv` (port `operator delete`) |
| 19 | euser | @650 | `_ZN4User5PanicERK7TDesC16i` |
| 20 | euser | @651 | `_ZN4User6AllocLEi` (`new(ELeave)`) |
| 21 | euser | @654 | `_ZN4User7AllocZLEi` (`new(ELeave)`) |
| 22 | euser | @2123 | `_ZN5CBase10Extension_EjRPvS0_` |
| 23 | euser | @2126 | `_ZN5CBaseD2Ev` |
| 24 | euser | @822 | `_ZN5TRect12IntersectionERKS_` |
| 25 | euser | @825 | `_ZN5TRect4MoveERK6TPoint` |
| 26 | euser | @826 | `_ZN5TRect4MoveEii` |
| 27 | euser | @838 | `_ZN5TRectC1ERK5TSize` |
| 28 | euser | @841 | `_ZN5TRectC1Eiiii` |
| 29 | euser | @953 | `_ZN6TDes164CopyERK7TDesC16` |
| 30 | euser | @968 | `_ZN6TDes166AppendERK7TDesC16` |
| 31 | euser | @984 | `_ZN6TDes169AppendNumEx` |
| 32 | euser | @1088 | `_ZN7CActive6CancelEv` |
| 33 | euser | @1121 | `_ZN7HBufC167NewMaxLEi` |
| 34 | euser | @1379 | `_ZN9CPeriodic4NewLEi` (animation timer) |
| 35 | euser | @1381 | `_ZN9CPeriodic5StartE27TTimeIntervalMicroSeconds32S0_9TCallBack` |
| 36 | euser | @1584 | `_ZNK17RPointerArrayBase15FindIsqUnsignedEj` |
| 37 | euser | @1590 | `_ZNK17RPointerArrayBase2AtEi` |
| 38 | euser | @1593 | `_ZNK17RPointerArrayBase5CountEv` |
| 39 | euser | @1599 | `_ZNK4TKey7CompareEii` |
| 40 | euser | @1649 | `_ZNK5TRect5WidthEv` |
| 41 | euser | @1651 | `_ZNK5TRect6HeightEv` |
| 42 | euser | @1751 | `_ZNK6TPointngEv` |
| 43 | euser | @1807 | `_ZNK7TDesC163PtrEv` |
| 44 | euser | @2106 | `_ZNK7TDesC164LeftEi` |
| 45 | fbscli | @22 | `_ZN10CFbsBitmap4LoadERK7TDesC16li` (glyph MBM load) |
| 46 | fbscli | @26 | `_ZN10CFbsBitmap6CreateERK5TSize12TDisplayMode` |
| 47 | fbscli | @31 | `_ZN10CFbsBitmapC1Ev` |
| 48 | cone | @634 | `_ZN10CCoeStatic20CCoeStatic_Reserved1Ev` |
| 49 | cone | @635 | `_ZN10CCoeStatic20CCoeStatic_Reserved2Ev` |
| 50 | cone | @4 | `_ZN10CCoeStaticC2E4TUidNS_6TScopeE` |
| 51 | cone | @8 | `_ZN10CCoeStaticD2Ev` |
| 52 | cone | @119 | `_ZN22MCoeForegroundObserver33MCoeForegroundObserver_Reserved_1Ev` |
| 53 | cone | @120 | `_ZN22MCoeForegroundObserver33MCoeForegroundObserver_Reserved_2Ev` |
| 54 | cone | @660 | `_ZN22MCoeForegroundObserverC2Ev` |
| 55 | cone | @165 | `_ZN7CCoeEnv22AddForegroundObserverLER22MCoeForegroundObserver` |
| 56 | cone | @171 | `_ZN7CCoeEnv24RemoveForegroundObserverER22MCoeForegroundObserver` |
| 57 | cone | @181 | `_ZN7CCoeEnv6StaticE4TUid` |
| 58 | cone | @182 | `_ZN7CCoeEnv6StaticEv` |
| 59 | gdi | @223 | `_ZNK5CFont11MeasureTextERK7TDesC16PKNS_17TMeasureTextInputEPNS_18TMeasureTextOutputE` |
| 60 | gdi | @310 | `_ZNK5CFont14AscentInPixelsEv` |
| 61 | gdi | @311 | `_ZNK5CFont14HeightInPixelsEv` |
| 62 | gdi | @224 | `_ZNK5CFont15DescentInPixelsEv` |
| 63 | gdi | @313 | `_ZNK5CFont17CharWidthInPixelsE5TChar` |
| 64 | gdi | @314 | `_ZNK5CFont17TextWidthInPixelsERK7TDesC16` |
| 65 | bitgdi | @14 | `_ZN10CFbsDevice13CreateContextERP9CFbsBitGc` |
| 66 | bitgdi | @44 | `_ZN16CFbsBitmapDevice4NewLEP10CFbsBitmap` |

</details>

EUSER ordinal binding is authoritative: the staged prebuilt `qemu-port/EUSER.DLL`
exposes exactly the 2503 ordinals `bx86gcc/euseru.def` declares, and the
contract test checks that plus every ordinal against its def, rejecting any
marked `ABSENT`.

## The one blocker: ACTIVITYMANAGER

The MMP's sixth `LIBRARY` is `ACTIVITYMANAGER`, and **that library does not
exist in this workspace in any form that can be bound**:

* upstream `oss.FCL.sf.os.ossrv/genericservices/s60compatibilityheaders/
  activitymanager/activitymanager.h` is an empty shim whose body is
  `#include <bafl/activitymanager.h>` — a pointer at the Symbian-supplied
  header that ships with the binary library;
* BAFL's genuine EABI def (`apputils/eabi/BAFLu.DEF`) exports no
  `CUserActivityManager` member at all, and no other def in the tree does.

So the two call sites of genuine `AknPictographAnimator.cpp`
(`CUserActivityManager::NewL`, `->Start(...)`) fall back to zero-returning port
stubs generated into `imports/aknpictographimpl_stubs.S` and recorded in
`obj/aknpictographimpl_stubs.json`:

```
_ZN20CUserActivityManager4NewLEN7CActive9TPriorityE
_ZN20CUserActivityManager5StartEi9TCallBackS0_
```

The stub list is **closed** in `MODULES[...]["allowed_stubs"]`: any other
undefined symbol stops the build instead of becoming a zero, and the contract
test proves that by re-running the build with the list emptied.

Consequence, stated plainly: with the fallback in effect there is no activity
monitoring. `NewL` answers NULL, `Start` is a no-op that never touches its NULL
`this`, and `delete iUserActivityManager` is null-checked (CBase's destructor is
virtual, so the delete never reaches a destructor for a null pointer). The
animator still runs off its genuine `CPeriodic` timer, so animated pictographs
keep cycling, but they will not pause while the user is active. Removing the
fallback needs a genuine `ACTIVITYMANAGER` source or a BAFL image that exports
it — nothing here guesses at either.

## Runtime requirements (nothing is faked to avoid them)

* **Glyph art is never embedded.** `AknPictographFactory::LoadBitmapsL` reads
  the genuine resource files `z:\resource\aknpictograph<12|16|18|24|30>.mbm`
  and `...mask<hh>.mbm` through `CFbsBitmap::Load`; the glyph tables come from
  the upstream generated headers `generated/AknPictographDefinitions.h` and
  `generated/AknPictographRange.h`, compiled unmodified. If those MBMs are not
  in the FAT the load fails with the genuine `User::LeaveIfError` — the
  pictograph is not drawn, rather than something invented being drawn. This
  chunk contains no bitmap payload: the only art files under it are casefold
  symlink aliases into the read-only upstream `generated/` tree, and the image
  itself has empty data/bss.
* Providers must be resident, exactly as built: `EUSER.DLL` (prebuilt),
  `FBSCLI.DLL`, `CONE.DLL`, `GDI.DLL`, `BITGDI.DLL` in `genuine/build/`. The
  build refuses to bind a provider whose image is absent.

## Scope

This chunk owns `qemu-port/genuine/aknpictographimpl/**` only. It writes one
artifact, `genuine/build/AKNPICTOGRAPHIMPL.DLL`, and stages nothing: no
manifest entry, no `z:\sys\bin` install, no change to `kernelhwsrv/` or
`upstream-symbian/` (both read-only here). Registry/loader wiring for the image
is somebody else's manifest.
