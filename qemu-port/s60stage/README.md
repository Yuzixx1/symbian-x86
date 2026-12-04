# s60stage -- S60 UI staging set

Static preparation for the genuine-S60 boot integration wave. No boot list
here is applied: `variant/e32load.cpp` (`kGenuineBootList`) is untouched.

* `manifest.json` -- every E32 image in `genuine/build/` the S60 UI chain
  needs, with UID3, size, kind and role, plus the images deliberately NOT
  staged (ELF intermediates, alternate file-server builds, probe/smoke EXEs).
* `../tools/r1_genuine_s60stage_test.py` -- static closure check: walks the
  PE2 import blocks of every manifest image (and every transitive provider
  DLL), resolves each provider by file name in `genuine/build/` (EUSER comes
  from the port root), and verifies every referenced ordinal is inside the
  provider's export count and does not land on a trap slot
  (`push <ordinal>; jmp E32MissingExportTrap`). It reports missing
  providers, out-of-range ordinals and trapped ordinals precisely, then
  prints `CLOSURE STATUS: CLOSED` / `OPEN`.

Run from `qemu-port/`:

    python3 tools/r1_genuine_s60stage_test.py

Exit 0 = closed, 1 = hard gaps (listed), 2 = stale manifest.

## Current closure status

CLOSED (74 manifest images, 13889 imports, 0 hard gaps, 11 known-trap warnings).
New since the ph16 refresh: `BAKSRV.DLL`, `BAKSRVS.EXE`, `EIKBACKUPSRV.DLL` (the genuine
BAFL backup-server chain FeatMgrServer's `CBaBackupSessionWrapper::NewL()` needs;
baksrvs.exe is launched on demand by `RBaBackupSession::StartServer` -- never
typed at the prompt).
Both former hard gaps are resolved: `10281F13.DLL`'s
`aknlayout2scalable.dll` import (15 ordinals) is provided by
`AKNLAYOUT2SCALABLE.DLL` (uid3 `0x102040d7`), and `CASOFTWAREREGISTRY.DLL`'s
`cautils.dll` import is provided by genuine `CAUTILS.DLL` (uid3 `0x2001cb55`,
105 exports; ord 59 = `MenuUtils::InitTextResolverSymbianL` real body, not a
trap). New staged images since the original manifest: `AKNLAYOUT2SCALABLE.DLL`,
`AKNNOTIFY.DLL`, `AKNSKINSRV.DLL`, `AKNSKINSRVMAIN.EXE`, `EWCLIENT.E32`,
`CASOFTWAREREGISTRY.DLL`, `CAUTILS.DLL`, `CACLIENT.DLL`, `AVKON.DLL`.

New since this refresh: `BCTESTPANE.E32` (genuine bctestpane S60 AvKon app,
uid3 `0x2000475a`, 6256 bytes, EXE). It is not in `genuine/build/`, so its
manifest `file` is the port-root path `genuine/bctestpane/BCTESTPANE.E32`,
which the s60stage closure test resolves via the port-root fallback. Its chrome
(status pane layout `R_AVKON_STATUS_PANE_LAYOUT_USUAL`, softkeys
`R_AVKON_SOFTKEYS_OPTIONS_BACK`, the `EIK_APP_INFO` furniture) is built from
its own `BCTESTPANE.RSC` plus the resident genuine `AVKON.DLL`/`EIKCOCTL.DLL`/
`EIKCORE.DLL`/`CONE.DLL`/`APPARC.DLL`. The AvKon resource table those defines
come from is staged as `resources/avkon.rsc`/`avkon.rsg` (genuine rcomp 8.2
output of the `genuine/avkon` build, uid3 `0x00008cc0`, 542 resources) and
added to `../resources/manifest.json`; `BCTESTPANE.RSC` itself is not staged
here (see `genuine/bctestpane/README.md` blocker 2). Provider names
`euser/apparc/cone/eikcore/eikcoctl/avkon` are all under the 15-char import-key
truncation limit, and the closure check reports `BCTESTPANE.E32` closed with 0
traps.

Also new since this refresh: `FEATMGR.DLL` (uid3 `0x10005a2b`, 7060 bytes,
DLL, genuine Feature Manager; 58 positional exports, ord 1-3 =
`InitializeLibL`/`UnInitializeLib`/`FeatureSupported`), `FEATMGRSERVER.EXE`
(uid3 `0x10205054`, 22740 bytes, EXE, genuine Feature Manager server; no
exports), `AKNPICTOGRAPH.DLL` (uid3 `0x10207364`, 796 bytes, DLL, genuine
AvKon pictograph interface; 1 export `CAknPictographInterface::NewL`) and
`AKNPICTOGRAPHIMPL.DLL` (uid3 `0x00000000`, 29708 bytes, DLL, genuine AvKon
pictograph implementation; uid3 0 — loaded by name only; 1 export, the
pictograph drawer factory). All four live in `genuine/build/` (plain `file`
entry, no `fat_name`), import only staged providers, and close with 0 traps.
`AKNPICTOGRAPH.DLL` binds `featmgr.dll` (ord 1-3) to the staged `FEATMGR.DLL`;
`AKNPICTOGRAPHIMPL.DLL` binds `fbscli`/`cone`/`gdi`/`bitgdi`/`euser`.

Genuine `CACLIENT.DLL` (uid3 `0x20022f81`, 48516 bytes, 219/219 positional
exports from the genuine eabi `caclientu.def`, 138 imports across euser 73 /
cautils 48 / apgrfx 10 / estor 5 / bafl 2) is the content-storage client API
`HSMENUSERVICEPROVIDER.DLL` imports as `caclient.dll`, and it adds the tenth
known-trap warning (`apgrfx.dll` ord 297).

Genuine `AVKON.DLL` (uid3 `0x100056c6`, 1,041,612 bytes) is the S60 UI library
itself: 4577 positional exports (4306 real bodies, 271 ABSENT/RTTI trap slots),
633 PE2 imports across the 6 provider blocks the loader allows (euser 323, gdi
35, fbscli 39, ws32 95, apparc 34, eikcore 107), and it adds the eleventh
known-trap warning (`eikcore.dll` ords 94,141,304,305,306,307,310,311).
**Caveat, not a hard gap:** it genuinely imports 14 providers / 913 slots, but
`KE32MaxImportDlls = 9` and `KE32MaxImportSlots = 640` cap a PE2 image at 6
real blocks here, so the remaining 1465 symbols are linked against fail-closed
provider stubs (1131 distinct symbols, used internally at 11620 call sites —
including 83 stubbed constructors and no-op `operator delete`). The real
providers already exist in `genuine/build/`; deleting the affected names from
`STUB_PROVIDERS` restores the real imports as soon as those caps rise or the
stubs move to a second AVKON-hosted image. Nothing new has to be built. Audit:
`../docs/AVKON_STUB_RISK.md`.

Built but deliberately NOT staged (see `not_staged` in `manifest.json`):

* `HSMENUSERVICEPROVIDER.DLL` -- imports `caclient.dll` +
  `casoftwareregistry.dll`; **both providers are staged now**, so it is
  stageable as of this refresh. Kept out pending the S60 menu-service launch
  wave, which has to account for its own 14 export traps.
* `HSAPPLICATION.E32` -- its import closure is complete (euser, efsrv, apgrfx,
  cone, `HSDOMAINMODEL.DLL`, `HSUTILS.DLL`, both present in `genuine/build/`)
  and the S60 launch harness already stages it from `LAUNCH_STAGE`. It stays
  out of the manifest because the GUI boot harness deliberately swaps it for
  the `\guishell` fixture.

Twelve KNOWN-TRAP warnings (ABSENT/RTTI stubs in FBSCLI, APPARC, APFILE,
APGRFX, CONE, EIKCORE, TAGMA, LINEBREAK and BAFL; 8 of the twelve are
`AVKON.DLL` -> `EIKCORE.DLL`, 1 is `CACLIENT.DLL` -> `APGRFX.DLL` ord 297);
these fault only if the imported path actually runs at runtime, and are
informational, not gate failures.

## Proposed genuine launch order (documentation only)

The order follows genuine Symbian startup shape (EUSER -> EFILE/EFSRV ->
ESTART -> servers -> shell) and the PE2 import dependencies measured by the
stage test. Each stage only imports from earlier stages, so starting them in
this order never hits an unbound provider:

1. **Kernel-booted base** (estart's own chain, already proven by
   `r1_genuine_gui_boot_test.py`):
   `EFILE.E32` (file server; owns the single file-server slot, staged with
   `EFAT32.FSY` on disk) -> `EFSRV.DLL`/`EFAT32.FSY` are its providers ->
   `estart_.E32` (ESTART.E32) starts the domain manager `dm_domainsrv.E32`
   and then the app-framework servers.
2. **CENTRALREPOSITORYSRV** (UID3 `10202be9`) -- central repository. Early:
   ECOMSERVER and the UI layer read repository keys during init; its own
   imports (euser, efsrv, estor) are all stage-1 closed.
3. **ECOMSERVER** (UID3 `10009d8f`) -- ECOM plugin framework. Needed before
   anything that resolves plugins: CHARCONV, FREETYPE and CAAPPSCANNER
   import `ecom.dll`; APSERV's app-scanner path uses it. Depends only on
   stage 1-2 (estor, hal).
4. **EWSRV / WSERV + FBSERV** -- window server and font/bitmap server, with
   the graphics resident set they pull in: `GDI, BITGDI, FBSCLI, SCDV, SG,
   WSGRAPHICDRAWER, FNTSTR, FREETYPE, HAL, WS32` (EWSRV additionally
   supports the legacy chain). WSERV imports wsgraphicdrawer; FBSERV imports
   sg/fntstr; both need GDI/BITGDI/FBSCLI first. The GUI-boot gate already
   proves this pair binds.
5. **APSERV + APSEXE** -- application architecture server; APSERV runs
   `APSEXE.EXE` (the recognisers/app-info slave, UID3 `10003a3f`). Providers
   `APPARC, APFILE, APGRFX, APLIST, APSTART, BAFL, ESTOR` must be resident
   first (APSERV imports 50 APGRFX and 39 ESTOR ordinals). CAAPPSCANNER
   (ECOM plugin) attaches here; CAMENU's app-arc use comes after.
6. **CAMENUSERVER** (UID3 `20022f90`) with `CAMENU.DLL` -- camera-menu/
   application-side server the S60 UI framework expects; imports camenu +
   euser only, so any point after stage 5 works.
7. **S60 AVKON layer** (no server, resident DLLs): `CONE, EIKCORE, EIKCTL,
   EIKCOCTL, EIKDLG, EIKCDLG, EIKSRV, EIKSRVC, EIKSRVUI, EIKALERT, ETEXT,
   TAGMA, FIELD, FORM, LINEBREAK, CHARCONV`, then the S60-specific
   `AKNSKINS, AKNICON, AKNSKINRENDERLIB, AKNSKINSRV (+AKNSKINSRVMAIN),
   AKNNOTIFY` and layout data `10281F13.DLL` + `AKNLAYOUT2SCALABLE.DLL`.
   Order inside the layer follows import direction: CONE/GDI-based DLLs
   before EIK*, EIKCORE before EIKCTL/EIKCOCTL/EIKDLG, ETEXT+ESTOR before
   FORM/TAGMA.
8. **HSAPPLAUNCHER** (UID3 `20022f36`) -- homescreen application launcher,
   the top of the chain: imports euser + centralrepository only, so it comes
   once CENTRALREPOSITORYSRV is up.

Known gaps still open (see the closure status above):

* None in the staged closure: `CASOFTWAREREGISTRY.DLL` (UID3 `2002dcf5`) and
  its `cautils.dll` import (ordinal 59) are both closed by staged genuine
  `CAUTILS.DLL`; the gate reports 0 hard gaps.
* `CACLIENT.DLL`, `HSDOMAINMODEL.DLL` and `HSUTILS.DLL` have all landed in
  `genuine/build/`, so `HSMENUSERVICEPROVIDER.DLL` and `HSAPPLICATION.E32` are
  no longer blocked on missing providers; both are still held out of the
  manifest for the launch-order reasons above, not for want of an image.
* `_ZTHN8_NK18HSWIDGETHOSTVISUAL5SHAPEEV.DLL` in `genuine/build/` is a stale,
  misnamed duplicate of `HSDOMAINMODEL.DLL` (byte-identical, UID3 `20022f38`):
  a C++ thunk symbol was used as an output filename by
  `genuine/hsdomainmodel/build_hsdomainmodel.py:471`. It is not a manifest
  image; its removal belongs to that builder's owner.
* `EFAT32.FSY` must be on the boot volume for EFILE even though nothing
  imports it by name (not an E32 image, kept out of the manifest).

## FAT volume manifest (static snapshot)

`volume_manifest.json` is a frozen `source` -> FAT-destination map of the
staged volume: `source` is relative to `qemu-port/`, `fat` is relative to the
FAT root `\`, and `harnesses` tags which harness stages it. Verified by
`../tools/r1_s60_volume_manifest_test.py` (run from `qemu-port/`):

    python3 tools/r1_s60_volume_manifest_test.py

It checks every listed source exists, that both harnesses still derive their
staged sets from `manifest.json`, `../resources/manifest.json` and
`../graphics/manifest.json` (`_manifest_stage` / `_resource_stage` compared to
an independent re-derivation), and that no FAT destination collides. Static
only: no QEMU, no build, no writes. Exit 0 = PASS, 1 = FAIL.

Counts (current, 2026-11-27 after FEATMGR/AKNPICTOGRAPH landed): `s60stage/manifest.json`
lists 70 images (68 with a source in `genuine/build/`; EUSER comes from the
port root, BCTESTPANE from `genuine/bctestpane/`); `volume_manifest.json`
has 88 entries (unchanged); `r1_genuine_gui_boot_test.py` stages 85 and
`r1_genuine_s60_launch_test.py --dry-run` stages 87 (the reported count,
from the previous snapshot — re-derive after this manifest change);
the union is 88 distinct source->FAT maps. Both staged-set tests pass
(`r1_genuine_s60stage_test.py`: CLOSED / 11406 imports / 0 hard gaps /
12 known-trap warnings; `r1_s60_volume_manifest_test.py`: 26 PASS, 0 FAIL).
For live counts (so future
drift is detectable), run `python3 tools/s60_status.py` from `qemu-port/`. The
GUI boot set swaps the S60-only `HSAPPLICATION.E32`, `HSDOMAINMODEL.DLL` and
`HSUTILS.DLL` for the `\guishell` fixture.
