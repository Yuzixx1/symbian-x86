# genuine/fbs — GENUINE FBSERV.E32 + SCDV.DLL

Builds two images from the read-only upstream trees, with port glue confined to
this directory:

| Image | Source MMP | Output |
|---|---|---|
| `fbserv.exe` font & bitmap server | `upstream-symbian/oss.FCL.sf.os.graphics/fbs/fontandbitmapserver/group/FBSERV.MMP` → `../sfbs` | `genuine/build/FBSERV.E32` |
| `scdv.dll` generic screen driver | `.../graphicsdeviceinterface/screendriver/group/generic.mmp` (+ `scdv.mmh`: `linkas SCDV.DLL`, `deffile SCDV.DEF`) → `../sbit`, `../sgeneric` | `genuine/build/SCDV.DLL` |

```
python3 genuine/fbs/build_fbs.py                  # both images
python3 genuine/fbs/build_fbs.py --module scdv    # one image
python3 tools/r1_genuine_fbs_test.py              # build + 45 validation checks
```

Conventions come from `tools/genuine_build.py` (flags, defines, include roots,
`genuine/link_*.ld`, `parse_def`, `CODE_BASE`); PE2 packing with N provider
imports is `genuine/pack_multi.py`, i.e. the landed N-DLL loader. Neither
`upstream-symbian/` nor `kernelhwsrv/` is written to.

## Identity (from the MMPs)

- `FBSERV.E32`: uid `0x1000008C/0x10003A16`, `EPOCSTACKSIZE 16384`,
  `EPOCHEAPSIZE 0x10000 0x400000`, entry `_start` → `app_main` → genuine
  `E32Main` (FBSMAIN.CPP) → `process_exit`.
- `SCDV.DLL`: uid `0x10003B19/0x100001EC`, 45 exports taken positionally from
  `screendriver/eabi/SCDVU.DEF`.

## VBE-LFB adaptation (the only pixel path this port has)

`vbe/scdv_vbe.cpp` answers the display `HAL::Get`/`HAL::Set` attributes from the
port's live framebuffer: `UserSvr::ScreenInfo` →
`Exec::HalFunction(EHalGroupDisplay, EDisplayHalScreenInfo)` →
`variant/qemu_display.cpp DisplayHalFunction()`, which returns the Bochs VBE LFB
address and size (and enables the LFB before the first paint). This is the same
technique `genuine/ewsrv/edisp_glue.cpp` uses for the kernel-side edisp driver;
the upstream driver sources stay unmodified.

Deviations, all documented in that file:

- 32bpp only (`DisplayMode16M()` in the genuine `scnew.cpp` returns
  `EColor16MA`); the VBE LFB ignores the alpha byte, and the driver still blends
  in software.
- `EDisplayMemoryHandle` is refused on purpose so
  `CScreenDeviceHelper::AddressFirstPixel()` takes the absolute
  `EDisplayMemoryAddress` + `EDisplayOffsetToFirstPixel` path (no display chunk
  exists in the port).
- Twips assume 96 dpi.
- The MMP's `MACRO SYMBIAN_GRAPHICS_GCE` is **not** defined: the port has no
  surface-update server, so the classic non-GCE software path is built — the
  same one `group/scdv_switch.mmp` selects as its emulator default.
  `scdv_switch.mmp` itself is not built: it is a WINS-only dispatcher that uses
  Win32 `GetProcAddress`.

## Substitute stubs (audit blocker C/D: libraries absent from the tree)

`imports/` and `imports/inc/` supply what the genuine libraries would, so the
upstream sources compile and link unmodified:

- **FNTSTR — now the genuine external provider.** The local
  `fntstore_stub.cpp` is retired: FNTSTR.DLL (built by
  `genuine/fonts/fntstr/build_fntstr.py` from the textandloc fontstore) is
  wired in as an external provider, `inc/fntstore.h` / `inc/openfont.h` /
  `inc/linkedfonts.h` casefold-link the genuine textandloc headers so client
  references mangle to fntstr2U.def ordinals, and the fntstr import block
  binds against the real DLL. Legacy call sites whose prototypes predate the
  genuine ones (scoped-enum SetBaselineShift/SetScalingOption, const&
  linked-typeface Add methods, implicit TAlgStyle copy ctor / spec-args
  default ctor, TUint character code) are forwarded by
  `genuine/gdi/imports/fntstr_gap.cpp`. Remaining gap: ESTOR is still
  stubbed, so FNTBODY (.gdr) font-file loading still leaves with
  KErrNotSupported.
- **ESTOR** (`estor_stub.cpp`, `inc/s32*.h`): stream/store API; every transfer
  leaves `KErrNotSupported`.
- **ECOM — now the genuine provider** (`build_fbs.py` PROVIDER_DEFS `ecom`,
  `eabi/EComu.def`, `inc/ecom/ecom.h`): the `ecom_stub.cpp` link stub is
  retired; `REComSession` calls bind against the staged
  `genuine/build/ECOM.DLL`, so `CFbTop::LoadOpenFontLibraries` can enumerate
  `KUidOpenFontRasterizerPlunginInterface` and install the genuine FreeType
  rasteriser (`genuine/build/FREETYPE.DLL`, registered by
  `\resource\plugins\freetype.rsc` built by
  `genuine/fonts/freetype/build_freetype_rsc.py`).
- **EFSRV client — now the genuine provider** (`build_fbs.py` PROVIDER_DEFS
  `efsrv`, `eabi/efsrvu.def`). The local `RFs::Connect`/`RFile` subset is
  retired: it was a fake success (Connect returned `KErrNone` with no session,
  so the handle stayed unbound and any later session traversal faulted in the
  kernel — the GUIFIXTURE KERN-EXEC 0 class). FBSERV's font-file path now binds
  the genuine EFSRV client, so `Connect` fails closed when no file server
  answers. `port_shims.cpp` keeps only the heap, the missing-export trap and
  `Dll::Tls`. The `efsrv` provider had been listed with the MSVC-mangled
  `bx86/efsrvu.def`, which matches no gcc symbol, so before this the shim was
  the only definition in force; the import block binds 7 slots —
  `RFs::Connect`/`RFs::Close`, `RFile::Open`/`Close`/`AdoptFromClient`/
  `FullName`/`Modified`.
- **OST traces** (`inc/OpenSystemTrace.h`): no-ops; `glyphatlas.cpp` calls the
  OST macros unconditionally, so the macro surface must exist.

## FBSERV exports

`fbservu.def` exports only three `KFbServ*` data constants, and the port loader
rejects exports on non-DLL images (`variant/e32load.cpp:490`), so FBSERV is
built **without** an export directory and clients link those constants
statically. Restoring EXE exports is a loader change outside this chunk.

## Integrator constants (vbe/fbserv_constants.cpp)

`vbe/fbserv_constants.cpp` replaces upstream `sfbs/patchableconstants.cpp` in the
FBSERV build and supplies `CChunkPile::VirtualSize()` in place of `FBSCLI.DLL`'s.
Both are `@SYMPatchable` values a ROM build rewrites per device with `patchdata`,
because the defaults assume an address space this port does not have:

| Constant | genuine | port | why |
|---|---|---|---|
| `KFbServSharedHeapMaxSize` | 64 MB | 16 MB | EUSER doubles the maximum for the hybrid heap, so the genuine value asks for a 128 MB chunk; the port refuses it (measured below). |
| `CChunkPile::VirtualSize()` | 64-256 MB | 32 MB | genuine formula caps at `KFbServLargeChunkMaxVirtualSize` = 256 MB, which cannot be reserved here. |
| `KFbServWritableDataPagingMode`, `KFbServGlyphAtlasCacheLimit` | unchanged | | |

Measured on this port with FBSERV's own chunk shapes (HAL `EMemoryRAM` = 64 MB):
a 128 MB chunk heap returns NULL, a 128 MB disconnected chunk returns
`KErrNoMemory`, and `heap(16 MB max) + pile(32 MB)` is the largest pair that both
succeed. A NULL heap makes genuine `CFbTop::ConstructL` (FBSTOP.CPP:112-132) leave
before `iHeap` is assigned, and the genuine destructor (FBSTOP.CPP:53) then calls
`iHeap->Check()` unconditionally — a `#PF` in EUSER `RAllocator::Check` with
`this == 0`, which is exactly the fault this file removes.

## Patched copies (two files)

Both live in `patched/` and are applied through a generated symlink view (`src/`,
built by `source_view()`), because quoted includes resolve relative to the path
gcc opened. The originals under `upstream-symbian/` are untouched, and no other
source is patched.

`patched/glyphatlas.h` is the upstream header with
`friend CGlyphAtlas::CGlyphAtlas(TInt);` replaced by `friend class CGlyphAtlas;`
— the original is not valid C++ (RVCT accepted it, gcc does not).

`patched/FBSTOP.CPP` is the upstream file with one behavioural fix, applied to
both ECOM enumerations: `CFbTop::LoadOpenFontLibraries` (upstream FBSTOP.CPP:168)
and `CFbTop::LoadShaperFactories` (upstream FBSTOP.CPP:193). Each declared its
`RImplInfoPtrArray` on the stack and relied on the slot being zero. Genuine
`CArrayFixBase` writes only vptr/iLength/iGranularity/iCreateRep and leaves
`iCount`/`iBase` to the zero-filling allocator (`ub_array.cpp:313` —
`iCount=0; iBase=NULL;` are commented out there — and `e32base.inl:36`). A stack
instance therefore inherits whatever the previous frame left behind: with no ECOM
registry in the port, `REComSession::ListImplementationsL` leaves
`KErrNotSupported`, `ListImplementationsWithRetry` traps and swallows it, and the
array is never written. `Count()` then read a stale `0x5c` left by an earlier
UTF-16 path (`c:\Private\10003b20\fonts\updates`) and the loop called `At(0)`
through the stale `iBase`/vptr — the ring-3 Exc `0d` (`#GP`) at `0x300` that
killed FBSERV mid-`ConstructL`. The patch heap-constructs the array instead
(`new (ELeave)`), so `CBase::operator new`'s zero fill gives `iCount == 0`, and
keeps upstream's `ResetAndDestroy()` plus a cleanup-stack push for the
`new (ELeave)` that upstream's stack instance did not need. Zeroing the stack
object in place was rejected: `Mem::FillZ` over the whole object also clears the
vptr the constructor installed, and the virtual destructor at scope exit would
dispatch through NULL.

## No static initialisers

The port's loader runs no `.init_array`, so the build fails loudly if one
appears (`pack_multi.pack()` rejects unknown allocated sections) and the test
asserts the section is absent from both ELFs. Glue avoids file-scope objects
with constructors for this reason.

## Validation

`tools/r1_genuine_fbs_test.py` — 45 checks, all passing from a clean tree:
`tools/e32read.py` acceptance, genuine uid/stack/heap identity, header CRC,
positional `.def` checks for SCDV's 45 export ordinals (implemented slots resolve
to their own symbol; the 15 ABSENT typeinfo/vtable slots are trap stubs that
push their own ordinal), positional PE2 import checks (every IAT slot holds the
ordinal its provider `.def` assigns to that symbol; SCDV = euser+gdi,
FBSERV = euser+gdi+fbscli+sg), the HAL/VBE adaptation assertions, and FBSERV's
no-exports/entry/stack rules.
