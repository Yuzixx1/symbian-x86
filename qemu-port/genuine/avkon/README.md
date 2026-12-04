# genuine/avkon — the GENUINE AVKON.DLL

AVKON.DLL (UID2 0x1000008D, UID3 0x100056C6) built from the **unmodified**
upstream sources in `upstream-symbian/oss.FCL.sf.mw.classicui/uifw/AvKon/` —
the Series 60 UI framework layer above `genuine/uikon/`'s CONE / EIKCORE /
EIKSRV / EIKSRVC.  Build with `python3 genuine/avkon/build_avkon.py` (from
`qemu-port/`), verify with `python3 tools/r1_genuine_avkon_test.py`
(`--no-build` to skip the build).  Both wrap the proven genuine-source
pipeline: `tools/genuine_build.py` compile flags, the
`genuine/aplist/build_aplist.py` helpers, `genuine/pack_multi.py` PE2 packing
and `tools/e32read.py` validation.

## What is real

- **Sources**: all 195 translation units the real `group/avkon.mmp` SOURCE
  list names (parsed with the reference abld conditional model; the
  EikslbProtFactoryDisabled branch is taken, RD_SPLIT_VIEW off), compiled
  from `uifw/AvKon/src/` and its subcomponent directories.
- **Exports**: the genuine `EABI/AVKONU.def` (4577 entries), filled
  POSITIONALLY — slot n-1 is the symbol def line n names.  4306 slots hold a
  genuine body compiled from the tree; the rest are traps (see below).
- **Imports**: 16 real provider blocks — euser 323, cone 223, eikcore 107,
  ws32 95, aknskins 79, fbscli 39, gdi 35, apparc 34, bafl 33, apgrfx 24,
  aknlayout2scalable 23, estor 17, efsrv 12, bitgdi 7, eiksrvc 5, ecom 3
  slots (1059 total) — bound against the resident genuine DLLs in
  `genuine/build/`.  Every provider block is a genuine image with a genuine
  `eabi/*.def`; none is a fake.

## What is substituted (all inside this directory)

- `imports/inc/*.h` — hand-written substitute headers for Nokia-internal or
  not-yet-built surfaces the genuine sources include: touchfeedback,
  touchfeedbackadaptation (adds the concrete `CTouchFeedbackAdaptation`,
  also an `MCoeControlStateObserver`; `NewL()` returns NULL, every use is
  null-guarded), hwrmlight, in_sock, lbsposition, PtiDefs/PtiEngine/
  PtiKeyMappings/ptiindicdefs (PTI engine surface; `CPtiQwertyKeyMappings`
  derives from `MPtiKeyMappings` so the genuine `static_cast`s compile),
  Mediator*, cphcltemergencycall, keyguard/devicelock access APIs, tacticon,
  AknLayoutDef/AknLayoutConsts, featureids/bldvariant.hrh (KFeatureId*),
  ctsy/serviceapi/ctsydomainpskeys.h, settingsinternalcrkeys.h,
  startupdomainpskeys.h, coreapplicationuisdomainpskeys.h.  **UID, key and
  enum values in these are placeholders** (KCRUidSecuritySettings
  0x102824A5, KPSUidStartup 0x101F8765, KPSUidCtsyCallInformation
  0x101F8782, ...): the central-repository / RProperty stubs return
  KErrNotFound, which every caller treats as "feature off".
- `.mbg` substitutes (`imports/inc/avkon.mbg`, `callstatus.mbg`,
  `smiley.mbg`) — generated from every `EMbm*` name the sources use, with
  distinct sequential ids (the genuine sources `switch()` over them) plus
  `NAME_mask` variants for token-pasted spellings.
- `.rsg` generation — `rcomp` has no preprocessor, so each `.rss`
  (avkon.rss, AknPriv.rss, smiley.rss, plus eikctl/eikcoctl/eikcdlg) is run
  through `gcc -E -x c -P` first; an `EMbm` prescan of the preprocessed output
  feeds missing bitmap ids back into the `.mbg` substitutes (retry loop).
- `imports/avkon_prefix.h` — force-included into every TU (the uikon_prefix.h
  role): the uikon-layer substitute headers plus cone's FEP interfaces.
- Generated fallback stubs (`obj/avkon_stubs.json`, 1039 symbols) —
  zero-return asm for symbols no bound provider exports.  None of them is
  cap-forced any more (see "Provider selection and the loader caps"); they
  fall into three groups:

  | stubs | reason |
  |---|---|
  | 811 | the library's genuine image exists in `genuine/build/` and is staged in `s60stage/manifest.json`, but has no `PROVIDER_DEFS` entry (or the entry does not fit the 16-block cap): eikcoctl 520, eikctl 141, eikdlg 92, form 16, AknIcon 14, centralrepository 9, etext 7, AknNotify 7, linebreak 5 |
  | 196 | no image is built for the library at all: bmpanim 28, egul_datacaged 22, akncapserverclient 21, fontutils 18, cdlengine 13, numbergrouping 13, servicehandler 12, gfxtranseffect 12, akntransitionutils 9, cenrepnotifhandler 9, commonenginecr 8, fontprovider 4, AknLayout2 4, drtaeabi 4, featmgr 3, AknListLoaderTfx 2, numberconversion 2, oommonitor 2, drtrvct 2, plus `_ZTI5CBase`/`_ZTI13CArrayFixBase` (RTTI objects in euseru.def the `-fno-rtti` image cannot emit), the libstdc++/stdnew ABI trio `_Znaj`/`_ZdaPv`/`_ZdlPvj`, and `TDataType::TDataType()` |
  | 32 | no `.def` anywhere in the tree — the substitute-header surface (touchfeedback, PTI engine, hwrmlight, keyguard/devicelock, ctsy, `CFeedbackSpec`, ...) |

  787 of the 1039 still have call sites inside the image (6496 call
  relocations): `CdlEngine::GetFunction` 1409, `operator delete(void*,
  unsigned int)` 737, `TAknWindowLineLayout(TAknWindowComponentLayout const&)`
  615, `AknIconUtils::SetSize` 149.  Stubbed constructors fell 55 → 50 (963 →
  909 call sites): the two new provider blocks bind the
  `TAknWindowComponentLayout` / `TAknTextComponentLayout` ctors and
  `AknsUtils::SkinInstance()` (224 sites), which now reach genuine code.  The
  615-site `TAknWindowLineLayout` ctor is in `AknLayout2U.DEF`
  (`AKNLAYOUT2.DLL`), which this tree does not build — only
  `AKNLAYOUT2SCALABLE.DLL`, whose def carries the inverse
  `TAknWindowComponentLayout(TAknWindowLineLayout)` ctor and
  `CombineLines` — so it stays a no-op.  `operator delete` remains a no-op
  at those 737 sites, so leak behaviour is improved but not eliminated.
- `imports/port_shims.cpp` — `E32MissingExportTrap` (panics with the
  ordinal), the target of the generated trap stubs.

## Provider selection and the loader caps

`variant/qemu_variant.h` caps one image at KE32MaxImportDlls distinct
provider DLLs and KE32MaxImportSlots total IAT slots (mirrored as
`K_MAX_IMPORT_DLLS` / `K_MAX_IMPORT_SLOTS` in `tools/elf2e32.py`, enforced
again in `genuine/pack_multi.py`).  `build_avkon.py` no longer keeps a
hand-written stub list: `fit_provider_caps()` binds every resident provider
that has a genuine `eabi/*.def`, re-resolves, and only if a cap is exceeded
demotes the providers with the fewest imported symbols (recorded in
`obj/avkon_stubs.json` and printed).  With the caps at 16 / 2048 nothing is
demoted, so all 15 providers that AVKON references bind for real (16 blocks
once EUSER is counted).

The earlier 9-DLL / 640-slot caps forced 324 zero-return stubs (cone 223,
bafl 33, apgrfx 24, estor 17, efsrv 12, bitgdi 7, eiksrvc 5, ecom 3).  Those
are gone: the image now imports 1059 slots from 16 blocks and every one of
those calls reaches genuine code.

Headroom is now spent: 16 of 16 blocks and 1059 of 2048 slots are used, so a
17th provider needs either a demotion (which `fit_provider_caps()` would pick
as the provider with the fewest imported symbols) or a higher
KE32MaxImportDlls in `variant/qemu_variant.h` — outside this chunk.  The
largest remaining group is `eikcoctl` (520 symbols, 2006 def entries), so it
is the natural next block if the cap is raised; `AknLayout2` (4 symbols) would
need its `AKNLAYOUT2.DLL` built first, which this tree does not do.  Wiring
either still needs a runtime load check, since each new block is a new
resident DLL the image requires at load time.  The image's API shape is
unaffected either way — headers are the real ones; only runtime calls into
stubbed providers no-op.

## Trapped export slots (271 of 4577)

Filled positionally with `push <ordinal>; jmp E32MissingExportTrap`, never
shifted: 60 ABSENT-in-.def slots, 209 `_ZTI/_ZTS/_ZTV` typeinfo/vtable
objects (the image is built -fno-rtti), 2 `_ZThn.._` virtual thunks (host g++
lays vtables out at its own offsets, so the reference-mangled thunk names do
not exist).  Callers reach real functions through their own vtables, never
through these export slots.

## Deliberate build-ABI deviations

- **RTTI**: the build is `-fno-rtti` except `aknnavi.cpp`/`aknnavide.cpp`,
  which compile with `-frtti` (genuine `dynamic_cast`).
- **Macros**: the MMP_DEFAULT_MACROS set in `build_avkon.py`
  (TFX_USE_WCHANGE_EVENT, RD_UI_TRANSITION_EFFECTS_LIST/POPUPS/PHASE2,
  RD_SCALABLE_UI_V2, RD_ANIMATION_EFFECTS, RD_PREVIEW_POPUP, RD_TOUCH2,
  RD_BLANKING_TEXT, RD_NO_DIALOG_BORDERS) mirrors the reference abld
  environment; RD_UI_TRANSITION_EFFECTS_LIST must be ON (the #else branch of
  eikfrlbd.cpp has a genuine redeclaration bug).
- `-Wno-narrowing` (genuine TUid brace init) and `-fpermissive` (genuine
  "extra qualification" member spellings) are added to the shared flags.
