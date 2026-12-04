# genuine/bctestpane -- BCTESTPANE, the smallest genuine S60 5th edition AvKon app

The S60 5th edition `bctestpane` app/appui/document/view/container shape from

```
upstream-symbian/oss.FCL.sf.mw.classicui/classicui_plat/tsrc/bc/apps/
    S60_SDK5.0/bctestpane/            group/bctestpane.mmp, .rss, src/, inc/
```

built as a PE2 E32 EXE whose only imports are genuine AvKon/EikCtl/Cone/Uikon/
AppArc/EUSER exports, so the status pane and softkey chrome is produced by the
resident genuine `AVKON.DLL`, `EIKCOCTL.DLL`, `EIKCORE.DLL`, `CONE.DLL` and
`APPARC.DLL` code from the app's own resource file.

**Not staged.** No boot list, no manifest, no variant file names this image.

```
python3 genuine/bctestpane/build_bctestpane.py            # build + all gates
python3 genuine/bctestpane/build_bctestpane.py --selftest # trap-verifier self-check
```

Output: `genuine/bctestpane/BCTESTPANE.E32` (6256 bytes) plus `obj/`
intermediates, `obj/bctestpane.rsc` + `obj/bctestpane_reg.rsc` (the resource
artifacts) and `bctestpane_imports.txt` (provider, ordinal, symbol per IAT slot).

## The app

`E32Main` is the genuine S60 5th edition entry contract
(`commonuisupport/uikon/coresrc/EIKSTART.CPP`):

```cpp
GLDEF_C TInt E32Main() { return EikStart::RunApplication(NewApplication); }
```

and the five classes are the bctestpane ones, with the BC test-driver half
(`CBCTestUtil`, `bctestpanecase.cpp`) left out -- that half only drives the pane
cases, and `bctestutil.lib` is not a genuine image in this tree:

| file | class | does |
| --- | --- | --- |
| `src/bctestpaneapp.cpp` | `CBCTestPaneApp : CAknApplication` | `EikStart::RunApplication`, UID 0x2000475A |
| `src/bctestpanedocument.cpp` | `CBCTestPaneDocument : CEikDocument` | `CreateAppUiL` |
| `src/bctestpaneappui.cpp` | `CBCTestPaneAppUi : CAknViewAppUi` | `BaseConstructL(EAknEnableSkin)`, status pane + softkeys |
| `src/bctestpaneview.cpp` | `CBCTestPaneView : CAknView` | `BaseConstructL(R_BCTESTPANE_VIEW)`, owns the container |
| `src/bctestpanecontainer.cpp` | `CBCTestPaneContainer : CCoeControl` | `Draw` = null pen, gray solid brush (as upstream) |

`CBCTestPaneAppUi::ConfigureStatusPaneL()` is the chrome, and every call is a
genuine API:

```cpp
BaseConstructL( EAknEnableSkin );                      // reads EIK_APP_INFO
statusPane->SwitchLayoutL( R_AVKON_STATUS_PANE_LAYOUT_USUAL );
CAknTitlePane* titlePane = static_cast<CAknTitlePane*>(
    statusPane->ControlL( TUid::Uid( EEikStatusPaneUidTitle ) ) );
titlePane->SetTextL( KAppTitle );
cba->SetCommandSetL( R_AVKON_SOFTKEYS_OPTIONS_BACK );
```

Any missing pane or CBA leaves: nothing is faked and no pane is drawn by this
image itself.

The resource file (`group/bctestpane.rss`, rcomp'd by the build) carries the
furniture: `EIK_APP_INFO { menubar = ...; cba = R_AVKON_SOFTKEYS_OPTIONS_BACK; }`,
`AVKON_VIEW r_bctestpane_view`, `MENU_BAR` + `MENU_PANE` with `EAknCmdExit`.
Generated ids: `R_BCTESTPANE_VIEW 0xa47d004`, `R_BCTESTPANE_MENUBAR_MAIN
0xa47d005`, `R_BCTESTPANE_MENU 0xa47d006`; the EIK_APP_INFO sits at the standard
resource-file offset 3 (signature 1, default-name TBUF16 2).

## Imports (209 slots, 6 blocks, all genuine)

| provider | slots | def | image |
| --- | --- | --- | --- |
| euser | 9 | `kernelhwsrv/kernel/eka/bx86gcc/euseru.def` | prebuilt genuine `EUSER.DLL` |
| apparc | 6 | `appfw/apparchitecture/eabi/APPARCU.DEF` | `genuine/build/APPARC.DLL` |
| cone | 69 | `lafagnosticuifoundation/cone/eabi/CONEU.DEF` | `genuine/build/CONE.DLL` |
| eikcore | 58 | `commonuisupport/uikon/eabi/EIKCOREU.DEF` | `genuine/build/EIKCORE.DLL` |
| eikcoctl | 2 | `uifw/EikStd/EABI/EIKCOCTLU.DEF` | `genuine/build/EIKCOCTL.DLL` |
| avkon | 65 | `uifw/AvKon/EABI/AVKONU.def` | `genuine/build/AVKON.DLL` |

Within caps (`KE32MaxImportDlls=16`, `KE32MaxImportSlots=2048`,
`variant/qemu_variant.h`). The visible chrome calls: `CAknViewAppUi::BaseConstructL`
(avkon 367), `CAknAppUi::StatusPane` (2919), `CEikStatusPaneBase::ControlL`
(eikcoctl 1376), `CAknTitlePane::SetTextL` (avkon 360),
`CEikButtonGroupContainer::SetCommandSetL` (eikcoctl 880),
`EikStart::RunApplication` (eikcore 394). `SwitchLayoutL` and the container's
`CWindowGc` drawing go through the vtable, i.e. into the genuine CONE/EIKCOCTL/
WS32 implementations that constructed those objects -- no re-implementation.

## Build gates (fail closed, no stubs)

Compile flags and the define set are imported from `tools/genuine_build.py`
(`gb.COMPILE_FLAGS` / `gb.GENUINE_DEFINES`) plus `-Wno-narrowing` `-fpermissive`
(the genuine `TUid` brace init and "extra qualification" spellings); the
casefold include roots, two-pass link, `genuine/pack_multi.py` packing and
`tools/e32read.py` validation are the `genuine/guifixture` pattern.

1. Every undefined symbol must resolve against a genuine EABI def (`unknown=0`).
2. A def can name a slot the chunk later **trapped** (`push <ordinal>; jmp
   E32MissingExportTrap`): `EIKCOREU.DEF` still lists the EikCtl-owned
   `CEikStatusPaneBase` members EIKCORE does not implement. A trapped slot is
   skipped and the next def that implements it wins -- `ControlL` binds to
   `eikcoctl`, not `eikcore`.
3. The packed provider image is then read back: each import ordinal's export
   entry must point at real code, never at the 10-byte trap stub (200 slots
   verified, 0 traps). `--selftest` proves that check detects known-trapped
   avkon slots (3871/3872) and accepts real ones (360, eikcoctl 880/1376).
4. `tools/e32read.py` validates the packed image (EXE, x86, PE2, 6 dllrefs, 0
   exports).

## Port glue (owned, minimal, and the reason this is a fixture not genuine source)

* `src/*.cpp` -- the five classes above, minus the BC test driver; comments in
  each file name the upstream file it comes from.
* Global `operator delete` routed through genuine EUSER `User::Free` (gcc emits
  the C++ sized form, which no genuine def names).
* `CBCTestPaneDocument::SaveUIL/Reserved1/Reserved2` empty, and an explicit
  `SaveL` override: the AvKon chunk's substitute `<msaveobserver.h>` (this
  workspace's `APPARC.H` only forward-declares `MSaveObserver`) declares those
  three pure, and EIKCORE has no `_ZThn20_N12CEikDocument5SaveL...` thunk
  (`genuine/uikon/obj/eikcore_traps.json`), so inheriting the base vtable entry
  would bind a trap. `SaveL` calls the genuine `CEikDocument::SaveL`.
* `imports/bctestpane_prefix.h` -- force-included `e32std/e32base/e32debug` plus
  the AvKon chunk prefix.

## Blockers (all outside this directory; none is worked around here)

1. **`EikStart::RunApplication` is stub-blocked in the built EIKCORE.** Its
   `CApaCommandLine::GetCommandLineFromProcessEnvironment` and
   `CApaProcess::AddNewDocumentL` are no-op link stubs
   (`genuine/uikon/obj/eikcore_stubs.json`), so the genuine entry point cannot
   complete app start-up yet. The fixture keeps the real entry point; it does
   not route around it (unlike `genuine/guifixture`, the app must go through
   AppArc to have a resource file at all).
2. **No staged resource files.** The app needs `/resource/apps/BCTESTPANE.RSC`
   (built in `obj/`) and the AvKon/EikCtl resource files that own
   `R_AVKON_STATUS_PANE_LAYOUT_USUAL`, `R_AVKON_SOFTKEYS_OPTIONS_BACK` and the
   status-pane model; `AVKON.RSC` is not produced by `genuine/avkon` (it emits
   `obj/avkon.rsg` only). Nothing is staged here, so the chrome cannot resolve
   at runtime yet.
3. **AppArc registration.** `CEikApplication::ResourceFileName()` and
   `CEikAppUi::ReadAppInfoResourceL` find the app's `.rsc` through
   `RApaLsSession::GetAppInfo`, i.e. an AppArc-registered app (this build
   produces `obj/bctestpane_reg.rsc`, UID2 `KUidAppRegistrationResourceFile`);
   registration is not staged.
4. **Pre-existing launch blockers (2026-11-26),** `docs/S60_LAUNCH_BLOCKERS.md`
   and `genuine/guifixture/README.md`: FBSERV first ring-3 entry TSS/ESP0
   corruption, the 15-char import-key truncation, CENTRALREPOSITORYSRV `#UD`.
   This image does not depend on the truncation bug -- its provider names
   (`apparc`, `avkon`, `cone`, `eikcoctl`, `eikcore`, `euser`) are all under
   15 characters -- but it does need FBSERV/WSERV alive for its windows.
5. **Stack size** is 8192 bytes (hardcoded in `tools/elf2e32.py` /
   `genuine/pack_multi.py`), not the MMP's `EPOCSTACKSIZE 0x10000`.
