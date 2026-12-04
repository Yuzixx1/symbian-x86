# genuine/guifixture -- GUIFIXTURE, the port's first-window test fixture

A test fixture **built from genuine Symbian APIs, not genuine Symbian source**.
It opens the port's first real WSERV window and draws a deterministic colour
patch.  Built in advance of the three kernel fixes so it is ready to run the
moment they land; it is **NOT staged**: it is in no boot list, no manifest, no
variant file, and must not be added to one.

```
python3 genuine/guifixture/build_guifixture.py   # build genuine/guifixture/GUIFIXTURE.E32
python3 tools/r1_genuine_guifixture_test.py      # build + validate (no QEMU)
python3 tools/r1_genuine_guifixture_test.py --no-build
```

## What it does

`E32Main` performs the startup sequence of
`upstream-symbian/oss.FCL.sf.mw.classicui/commonuisupport/uikon/coresrc/EIKSTART.CPP:38-127`
step by step, in the app/appui template shape of
`classicui_plat/tsrc/bc/apps/S60_SDK3.0/bctestappfrm`
(`bctestappfrmapp.cpp:66-74` factory + `bctestappfrmappui.cpp:45-57`
ConstructL):

1. `CApaCommandLine::GetCommandLineFromProcessEnvironment` (genuine APPARC.DLL
   export) -- optional: the fixture is typed bare at the ESHELL prompt, so no
   AppArc launcher has attached a command line.  The fetch is attempted and
   its absence logged; the command line is not consumed below, so the fixture
   continues into the direct WS32 environment.  No AppArc behaviour is
   simulated or substituted.
2. Thread rename after the executable (EIKSTART.CPP:72-76).
3. Environment construction at the WS32 layer: `CActiveScheduler` install,
   `RWsSession::Connect` (WS32 70), `CWsScreenDevice` ctor + `Construct`
   (WS32 185/184), root `RWindowGroup` (WS32 159/156), `CWindowGc`
   (WS32 351).
4. The first window: `RWindow::Construct` (WS32 275) under the root group,
   `SetExtentErr` (87), `Activate` (107).
5. The deterministic patch: `CFbsBitmap::Create` (FBSCLI 26), drawn by a
   genuine `CFbsBitGc` (BITGDI 14 via `CFbsBitmapDevice::NewL` 44) with fixed
   RGB quadrants (red/green/blue/white), black border, and two fixed text
   lines (BITGDI 152-156); the same patch drawn through
   `CFbsScreenDevice::NewL(_L("SCREEN"), mode)` (BITGDI 56) + `CFbsBitGc` --
   a genuine direct screen-device draw through FBSERV/BITGDI.
6. Window content: `BeginRedraw` (265), `CWindowGc::Activate` (341),
   `CWindowGc::BitBlt` (332), `EndRedraw` (276); marker
   `GUIFIXTURE: window drawn`.
7. `env->Execute()` shape (EIKSTART.CPP:94): the scheduler runs until a
   `CPeriodic` stops it after 15 s, then the fixture exits `KErrNone` --
   deterministic lifetime, nothing drawn after the marker.

Every step checks its result.  Failure = a nonzero return or a
`User::Panic(_L("GUIFIXTURE"), ...)` -- **there are no simulated pixels and no
fake window contents anywhere in this fixture.**

## What is genuine, what is port glue

Genuine API, resident images (PE2 import blocks, ordinals from the genuine
EABI defs, 50 imports from 7 providers -- within `KE32MaxImportDlls=9`):

| provider | genuine def |
| --- | --- |
| euser | `kernelhwsrv/kernel/eka/bx86gcc/euseru.def` |
| ws32 | `oss.FCL.sf.os.graphics/windowing/windowserver/eabi/WS322U.DEF` |
| fbscli | `oss.FCL.sf.os.graphics/fbs/fontandbitmapserver/eabi/FBSCLI2U.DEF` |
| bitgdi | `oss.FCL.sf.os.graphics/graphicsdeviceinterface/bitgdi/eabi/BITGDI2U.DEF` |
| gdi | `oss.FCL.sf.os.graphics/graphicsdeviceinterface/gdi/eabi/GDI2U.def` |
| efsrv | `kernelhwsrv/userlibandfileserver/fileserver/eabi/efsrvu.def` |
| apparc | `oss.FCL.sf.mw.appsupport/appfw/apparchitecture/eabi/APPARCU.DEF` |

All the doc's ordinals were verified against these defs before use
(`docs/S60_QT_FREE_PATH.md` section 2): WS32 68/70/107/263/264/265/266/275/276/341,
FBSCLI 26, BITGDI 56/57/247 and 152-156.  The test additionally asserts no
used ordinal is one of the provider chunks' trapped export slots.

Compiled genuine, read-only: the genuine headers (`w32std.h`, `fbs.h`,
`bitstd.h`/`bitdev.h`, `gdi.h`, `APACMDLN.H`) drive the calls.  The include
tree reuses the case-folded roots the graphics/uikon chunks already maintain,
plus a two-line force-included prefix (`imports/guifixture_prefix.h`).

Port glue (owned, minimal, and the reason this is a *fixture* and not genuine
source):

* `guifixture_app.cpp` -- the fixture program itself: template-shaped
  application/appui classes and the EIKSTART sequence performed directly.
* Global `operator delete` routed through genuine EUSER `User::Free`
  (gcc emits the C++ sized form, which no genuine def names; a do-nothing
  stub -- the UIKON-chunk approach -- would silently leak).

## Why E32Main does not call EikStart::RunApplication

The entry contract of `docs/S60_QT_FREE_PATH.md` is
`EikStart::RunApplication(NewApplication)`.  In the **built** EIKCORE.DLL that
path is currently stub-blocked: `CApaCommandLine::GetCommandLineFromProcessEnvironment`
and `CApaProcess::AddNewDocumentL` are no-op link stubs recorded in
`genuine/uikon/obj/eikcore_stubs.json` (EIKCORE has 303 absent-library stubs;
CONE.DLL has 161, including `RWsSession::Connect`).  Calling
`EikStart::RunApplication` today would dereference a NULL command line before
ever reaching `NewApplication`.  The fixture therefore performs the same
EIKSTART.CPP sequence directly against the genuine WS32/FBSCLI/BITGDI/APPARC
exports.  Once CONE/EIKCORE are rebuilt with real ws32/apparc providers, the
fixture should be upgraded to the literal
`return EikStart::RunApplication(NewApplication);` one-liner.

## REQUIRED before launch

**This fixture must only be launched after these three kernel bugs are fixed
at root cause** (no workaround stubs; `docs/S60_QT_FREE_PATH.md` section 4):

1. **FBSERV first ring-3 entry frame / shared TSS ESP0 corruption** (reason=13
   `Exc 0d`; not `ChunkAdjust` -- chunk execs 107/108/109/110 are genuine and
   succeed); the FBS server must stay up (`CFbsScreenDevice`/`CFbsBitmap` need it).
2. **15-char import-key truncation** -- `KE32DllKeyLen=16` +
   `e32load.cpp:740` cut long DLL names (`centralrepository` ->
   `centralreposito`).
3. **CENTRALREPOSITORYSRV #UD** -- ring-3 CS with ring-0 SS iret frame at the
   first `WaitForAnyRequest` (`docs/S60_LAUNCH_BLOCKERS.md:23-37`).

Additionally (documented gap, not one of the three): the fixture is launched
bare from ESHELL, not through AppArc, so step 1's command-line fetch is
optional and no real AppArc environment exists.  The EIKCORE/CONE stub
situation above must be resolved for any UIKON-layer variant of this fixture.
Do NOT run QEMU from the build/test here, and do NOT stage the image: no boot
list, no manifest, no variant change.
