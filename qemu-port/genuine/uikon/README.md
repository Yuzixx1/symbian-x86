# Genuine UIKON images: cone.dll, eikcore.dll, eiksrv.dll, eiksrvc.dll

Chunk 3c of [GUI_BUILD_PATH_AUDIT.md](../../docs/GUI_BUILD_PATH_AUDIT.md): build
the UIKON/CONE client+server libraries as **PE2 E32 DLLs from the unmodified
upstream sources** named by their real MMPs.

| output | sources (read-only) | MMP | exports | UID2/UID3 |
| --- | --- | --- | --- | --- |
| `genuine/build/CONE.DLL` | `lafagnosticuifoundation/cone/src` (22) | `CONE.MMP` | `eabi/CONEU.DEF` (740) | `0x1000008D`/`0x10003A41` |
| `genuine/build/EIKCORE.DLL` | `commonuisupport/uikon/coresrc` (24) | `EIKCORE.MMP` | `eabi/EIKCOREU.DEF` (594) | `0x1000008D`/`0x10004892` |
| `genuine/build/EIKSRV.DLL` | `commonuisupport/uikon/srvsrc` (7) | `eiksrv.mmp` | `eabi/EIKSRVU.DEF` (181) | `0x1000008D`/`0x10003A4A` |
| `genuine/build/EIKSRVC.DLL` | `.../srvsrc/EIKSRVC.CPP` (1) | `EIKSRVC.MMP` | `eabi/EIKSRVCU.DEF` (29) | `0x1000008D`/`0x100053B1` |

`kernelhwsrv/` and the `upstream-symbian/` clones are **never written**; the test
asserts that (`git status` on all three source trees must stay clean). Every
generated file lands in `genuine/uikon/{inc,obj}/` (git-ignored) or
`genuine/build/`.

```bash
python3 genuine/uikon/build_uikon.py                 # all four images
python3 genuine/uikon/build_uikon.py --module cone --compile-only
python3 tools/r1_genuine_uikon_test.py               # build + verify (no QEMU)
python3 tools/r1_genuine_uikon_test.py --no-build    # verify existing images
```

Rebuilds are byte-identical (verified by md5 over two runs).

## What is genuine, what is port glue

Compiled genuine and unmodified: **every** MMP-listed source, plus the genuine
headers the tree already carries — `uikon/{coreinc,srvinc,coresrc,srvsrc}`,
`cone/{inc,src}`, `uilaf/inc` (LAF), `uigraphicsutils/gulinc` (GUL) and
`windowing/windowserver/inc` (`w32std.h` and the WSERV graphics headers, which
the audit had assumed were absent). Solveable include-order assumptions of the
finished `epoc32/include` are handled by `imports/uikon_prefix.h`, force-included
with `-include` — that is the same "prefix header" role the SDK include root
played, and it shadows nothing real.

`imports/` supplies the SDK surface the tree genuinely lacks — the APPARC, BAFL,
ETEXT, ECOM, CENREP, FEPBASE, ASALT/ASSHD, MDA, VWS and message-window APIs, plus
UIKON supersets of the graphics chunk's
`barsc.h`/`barsread.h`/`bautils.h`/`estor.h`. The *declarations* are stand-ins;
the *bodies* of apparc, bafl, etext, estor and centralrepository come from the
resident genuine DLLs (see Providers below), not from `imports/`:

* **headers** (declarations only, used subset): `apparc.h`, `apaid.h`,
  `apacmdln.h`, `apaidpartner.h`, `apasvst.h`, `apfdef.h`, `apgcli.h`,
  `apgtask.h`, `apgaplst.h`, `apgwgnam.h`, `apgicnfl.h`, `apsscan.h`,
  `apgdoor.h`, `badesca.h`, `bamdesca.h`, `babitflags.h`, `baerrhan.h`,
  `babackup.h`, `bassnd.h`, `bautils.h`, `barsc.h`, `barsread.h`, `s32stor.h`,
  `estor.h`, `centralrepository.h`, `ecom.h`, `fepbase.h`, `frmtlay.h`,
  `txtfrmat.h`, `txtfmlyr.h`, `txtrich.h`, `mparser.h`, `savenotf.h`,
  `savepriv.h`, `vwsdef.h`, `viewcli.h`, `viewclipartner.h`, `vwsappst.h`,
  `vwsdefpartner.h`, `messagewindow.h`, `mdaaudiosampleplayer.h`,
  `mdaaudiotoneplayer.h`, `asshdalarm.h`, `asaltdefs.h`, `errorres.rsg`.
* **resolution shims**: a handful of names the sources `#include` but whose
  contents already come from `<e32base.h>`/`<e32std.h>` in the prefix
  (`basched.h`, `clock.h`, `baerror.h`, `utility.h`, …). They exist so the
  include resolves and add nothing; empty by design, not "to do".
* **link bodies**: not hand-written C++ but generated stubs. After compiling a
  module, `build_uikon.py` resolves every undefined symbol against EUSER and every
  provider `PROVIDER_DEFS` names (`gdi`, `fbscli`, `bitgdi`, `cone`, `eikcore`,
  `eiksrvc`, `eiksrv`, plus the genuine resident images built elsewhere in the
  port: `efsrv`, `ws32`, `bafl`, `apparc`, `apgrfx`, `etext`, `estor`,
  `centralrepository`, `ecom`, `hal`); whatever is left belongs to an absent
  library and gets a named link stub (`xor %eax,%eax; ret`) in
  `obj/<module>_stubs.S`, recorded in `obj/<module>_stubs.json`. Those bodies do
  nothing; they are counted per image by the test (CONE 84, EIKCORE 126,
  EIKSRV 29, EIKSRVC 5), and the test fails if a stub names a symbol a resident
  provider exports (a stale image rather than a missing library).

## Exports are positional

The MMP `DEFFILE` names (`CONE.DEF`, …) are dangling upstream, so exports come
from the `{eabi}` `*U.DEF` files: those are already Itanium-mangled GCC names,
so the map is the identity. The test checks the export directory **positionally**
— slot *n-1* must hold the linked address of the symbol def line *n* names — so a
dropped or reordered entry fails. Nothing is silently dropped.

Slots with no implementing symbol keep their ordinal and are filled with
`push <ordinal>; jmp E32MissingExportTrap`, and each has a justified cause:

| cause | CONE | EIKCORE | EIKSRV | EIKSRVC |
| --- | --- | --- | --- | --- |
| `ABSENT` in the genuine def (reference build has no body either) | 32 | 106 | 41 | 0 |
| `_ZTI`/`_ZTS`/`_ZTV` RTTI/vtable object (`-fno-rtti` images, like the rest of the port) | 40 | 23 | 11 | 1 |
| `_ZTh`/`_ZTv` virtual thunk (symbol embeds the reference base-class this-adjust; the substitute bases have port-local layout) | 0 | 3 | 0 | 0 |
| `St9__va_list` varargs mangling (reference spells `__va_list`, host gcc `__va_list_tag`) | 0 | 4 | 0 | 0 |

`obj/<module>_traps.json` records them; the test cross-checks the image against
it and fails if a slot traps *without* one of those causes.

## Imports

PE2 imports are grouped per provider DLL (the loader resolves each block against
its own resident DLL) with the ordinal taken from that provider's genuine
`{eabi}` def; EUSER keeps the genuine petran spelling, so the EUSER ordinal path
stays byte-identical to the landed EWSRV/EFSRV/GDI images. The test asserts every
block names a provider with a genuine def in the tree, every EUSER ordinal exists
in `bx86gcc/euseru.def`, and the slot count fits the loader limit.

### Providers

`PROVIDER_DEFS` in `build_uikon.py` is the whole table, in resolution order. Its
keys are the **lower-cased FAT stems** the loader derives the provider path from
(`variant/e32load.cpp:966`: `"ws32"` -> `\WS32.DLL`), so a key must match the
resident file name exactly — `centralrepository` (17 chars), never a shortening
of it, and never `cenrep`, which loads nothing. Each entry names a genuine
`{eabi}` def; a def path that does not exist is a hard build error
(`provider_exports()`), not a silently skipped provider — a skip would demote real
bindings to zero-return stubs invisibly. Every one of these defs is dense
(ordinals `1..N`) and its resident DLL exports exactly `N` symbols, so the
ordinal the block carries is the export slot the loader indexes:

| provider | def | exports | imported by |
| --- | --- | --- | --- |
| `gdi`, `fbscli`, `bitgdi` | graphics `{eabi}` defs | 397 / 282 / 292 | gdi: cone (16), eikcore (4); fbscli: eikcore (4); bitgdi: unused |
| `efsrv` | `kernelhwsrv/.../fileserver/eabi/efsrvu.def` | 421 | cone (2), eikcore (27), eiksrv (3) |
| `ws32` | `.../windowserver/eabi/WS322U.DEF` | 661 | cone (49), eikcore (32), eiksrv (7) |
| `bafl` | `ossrv/.../apputils/eabi/BAFLu.DEF` | 475 | cone (17), eikcore (22), eiksrv (2) |
| `apparc` | `appsupport/.../apparchitecture/eabi/APPARCU.DEF` | 346 | eikcore (45) |
| `apgrfx` | `.../eabi/apgrfx_legacyu.def` | 443 | eikcore (28) |
| `etext` | `textandloc/.../texthandling/eabi/ETEXTU.DEF` | 394 | eikcore (6) |
| `estor` | `persistentdata/.../store/eabi/estor3.def` | 771 | eikcore (14), eiksrv (6) |
| `centralrepository` | `.../centralrepository/eabi/CENTRALREPOSITORYU.DEF` | 86 | cone (6), eiksrv (5) |
| `ecom` | `ossrv/.../pluginfw/Framework/eabi/EComu.def` | 39 | cone (2), eikcore (2), eiksrv (7) |
| `hal` | `kernelhwsrv/halservices/hal/eabi/halu.def` | 6 | cone (1), eikcore (1) |

`ecom` and `hal` bind the plug-in framework (`REComSession::OpenL/Close/
CreateImplementationL/ListImplementationsL/DestroyedImplementation/NotifyOnChange`
plus `CImplementationInformation`) and the HAL user library (`HAL::Get`, `HAL::Set`)
against the genuine resident images `genuine/ecom/build_ecom.py` and
`genuine/providers/hal/build_hal.py` already produce — `\ECOM.DLL` (39 exports,
`EComu.def` positionally) and `\HAL.DLL` (6 exports, `halu.def` positionally).
Both are appended last in `PROVIDER_DEFS` so no symbol already bound to an earlier
provider moves to a different ordinal.

A provider entry can only bind what the resident image really exports, under the
mangling the caller really emits — the table cannot invent a name. APPARC is the
sharp case: it takes `TApaApplicationFactory` **by value** and exports
`CApaProcess::AddNewDocumentL(TApaApplicationFactory)` at `APPARCU.DEF` @166, so
`imports/inc/apparc.h`/`apfdef.h` must carry the genuine prototype and the
genuine four-word factory class (whose constructors are APPARC exports
@170-@175, @293-@294). A port-local substitute — a `const TApaApplicationFactory&`
parameter, an invented `AddNewDocumentL(TUid)` overload, or a one-word factory —
mangles to a name no def contains *and* frames a different argument size than the
APPARC callee reads, so it can only ever be a zero-return stub. Measured in this
image: `CApaCommandLine::GetCommandLineFromProcessEnvironment` binds `apparc` @243
(genuine 124-byte body at `APPARC.DLL` code+`0xe42`) and
`CApaProcess::AddNewDocumentL` binds @166 (genuine 110-byte body at code+`0x307a`),
and `EikStart::RunApplication`'s by-value factory parameter is 16 bytes — the same
shape `avkon/inc`-first consumers such as BCTESTPANE already compile against.

That makes CONE bind 226 slots over 8 blocks, EIKCORE 458 over 14, EIKSRV 191
over 9 and EIKSRVC 35 over 3 — all inside the 16 blocks / 2048 slots the loader
accepts. The test verifies every IAT slot **positionally** too: the ELF's
`<symbol>_slot` defsym names the thunk that jumps through each slot, and the
ordinal stored there must be the one that symbol's provider def gives it, so a
shifted or mis-grouped IAT fails even though the ordinal would still be in range.

## Remaining blockers

* Of the stubs that remain, none is exported by a resident image: the test
  refuses a stub whose symbol any `PROVIDER_DEFS` def names, so the table is
  applied exhaustively. What is left, measured per image:

  | remaining stubs | CONE | EIKCORE | EIKSRV | EIKSRVC |
  | --- | --- | --- | --- | --- |
  | a genuine `{eabi}` def exists in the tree, but no image is resident (or, `apserv`, is resident and not in the table yet) | 31 | 56 | 5 | 0 |
  | no def and no body anywhere in the tree (inline bodies in the genuine headers, `uiklaf` FEP/alarm settings, VWS structs) | 49 | 69 | 23 | 4 |
  | compiler C++ runtime (`operator new[]`, sized `delete`) | 4 | 1 | 1 | 1 |

  The first row is the next provider work, in payoff order: `uilaf`
  (`uilaf_unbranchedu.def`, 38 EIKCORE + 3 EIKSRV — but `commonuisupport/uilaf`
  carries only `eabi/`, `inc/`, `resource/` and `GROUP/`, no sources), `egul`
  (`EGUL_DATACAGEDU.DEF`, 16 CONE + 15 EIKCORE — `uifw/egul` is empty in this
  clone), `viewcli` (`VIEWCLIU.DEF`, 15 CONE — `uifw/viewserver` is empty),
  `apserv` (already resident as `genuine/build/APSERV.DLL`, 1 EIKCORE
  `CApaFsMonitor::NewL`), `alarmserver` (`AlarmSharedU.DEF`, 2 EIKSRV) and
  `clockanim` (`CLOCKU.DEF`, 2 EIKCORE). Each needs its own genuine image built
  first; a def with no resident DLL would fail this test's import check instead
  of binding anything, which is why only `ecom` and `hal` were added here.
* The third row is the C++ runtime (`_Znaj`, `_Znwj`, `_ZdaPv`, `_ZdlPvj`): the
  defs exist under `compsupp/`, `cppstdlib/` and `eka/`, but no runtime image is
  resident, so those stay zero-returning. The allocation paths these images
  actually exercise go through `CBase::operator new` in EUSER and bind for real.
* Nothing loads these images yet: there is still no `FBSERV.E32` and no
  `WSERV.E32` to host FBS/WSERV clients, and `kGenuineBootList` is (correctly)
  untouched by this chunk. Structural validation only, no runtime behaviour.
* `_ZTh`/`_ZTv` thunk ordinals and `__va_list` exports can only match once the
  real APPARC/ETEXT base-class layouts and the reference varargs mangling are
  reproduced; today those 7 EIKCORE/CONE slots are trapped, not implemented.
