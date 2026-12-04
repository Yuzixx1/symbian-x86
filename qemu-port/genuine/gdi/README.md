# Genuine graphics DLLs: gdi.dll, bitgdi.dll, fbscli.dll

Chunk 2 of [GUI_BUILD_PATH_AUDIT.md](../../docs/GUI_BUILD_PATH_AUDIT.md): build
the three graphics client libraries as **PE2 E32 DLLs from the unmodified
upstream sources** named by their real MMPs.

| output | sources (read-only) | MMP | exports | UID2/UID3 |
| --- | --- | --- | --- | --- |
| `genuine/build/GDI.DLL` | `oss.FCL.sf.os.graphics/graphicsdeviceinterface/gdi/sgdi` (21) | `GDI.MMP` | `eabi/GDI2U.def` (397) | `0x1000008D`/`0x10003B15` |
| `genuine/build/BITGDI.DLL` | `.../graphicsdeviceinterface/bitgdi/sbit` (18) | `BITGDI.MMP` | `eabi/BITGDI2U.DEF` (292) | `0x1000008D`/`0x10003B18` |
| `genuine/build/FBSCLI.DLL` | `.../fbs/fontandbitmapserver/sfbs` (17) | `FBSCLI.MMP` | `eabi/FBSCLI2U.DEF` (282) | `0x1000008D`/`0x10003A15` |

`kernelhwsrv/` and the `upstream-symbian/` clones are **never written**. Every
output lands in `genuine/gdi/{inc,obj}/` (generated, git-ignored) or
`genuine/build/`.

```bash
python3 genuine/gdi/build_gdi.py                  # all three DLLs
python3 tools/r1_genuine_gdi_test.py              # build + verify (no QEMU)
python3 tools/r1_genuine_gdi_test.py --no-build   # verify existing images
```

## Why a builder of its own

`tools/genuine_build.py` produces one PE2 import (EUSER) and can attach a `.def`
export directory; `genuine/pack_multi.py` produces N PE2 imports. A genuine DLL
needs **both at once**, which neither did. `build_gdi.py` therefore takes the
compile flags, define set, include roots, link script, `parse_def` and
`CODE_BASE` straight from `genuine_build.py`, packs with `pack_multi.pack()`
(now N provider DLLs), and patches the DLL UID1/UID2/UID3, `KImageDll` flag,
export directory and CRCs the way `genuine_build.patch_exports()` does.

Two links are needed, as in `genuine/ewsrv/build_ewsrv.py`: pass 1 measures
`.text` (the export directory is a zero-filled pad at its end), then the IAT is
placed 16-byte aligned after it and the final link defines one ABS symbol per
import slot at `0x400000+iat_start+4k`.

## Exports

The MMP `DEFFILE` names (`GDI2.def`, `BITGDI2.DEF`, `FBSCLI2.DEF`) are dangling
upstream, so exports come from the `{eabi}` `*U.def` files: those are already
Itanium-mangled GCC names, i.e. exactly what this toolchain emits, so the map is
identity. The result is checked against the `.def` **positionally**: export
slot *n* must be the symbol that line *n* names, so the table is byte-positioned
like the real library. Nothing is silently dropped — any unresolvable name
aborts the build.

29/13/12 slots are **deliberately trapped**: the `.def` exports `_ZTI*`
typeinfo objects (these images are built `-fno-rtti`, like the rest of the
port), plus `RGlyphDataIterator`/`RGlyphMetricsArray` (exported by gdi's `.def`,
implemented by no file in the tree) and `CChunkPile::Defragment*` (server-side
only). Those slots keep their ordinal — dropping them would shift every later
export — and are filled with `push <ordinal>; jmp E32MissingExportTrap`, so a
caller gets a named `E32MissingExport` panic instead of falling into whatever
code followed. `obj/<module>_traps.json` records them; the test cross-checks
each one's bytes.

## Imports

PE2 imports are grouped per provider DLL (the loader resolves each block
against its own resident DLL), with every ordinal taken from that provider's
genuine `{eabi}`/`bx86gcc` `.def`:

| image | providers |
| --- | --- |
| gdi | `euser` |
| bitgdi | `euser`, `gdi`, `fbscli`, `scdv` |
| fbscli | `euser`, `gdi`, `sg`, `scdv` |

Each import is a thunk `jmp *<sym>_slot`; the loader overwrites the slot with
the provider's export address. EUSER keeps the genuine petran spelling
(`euser{000a0000}[100039e5].dll`), so the EUSER ordinal path is byte-identical
to the already-passing EWSRV/EFSRV images.

## What is genuine, what is port glue

Compiled genuine and unmodified: all MMP-listed sources, plus libraries the MMPs
link that **the tree contains as source** — `palette` (colourpalette),
`linebreak`, `lookuptable` (gdi), and `stubrasterizer` (fbs) — instead of
separate DLLs the port does not build yet.

`imports/` supplies what the tree genuinely lacks (nothing in `kernelhwsrv/` or
the graphics clone defines these):

* **headers** (declarations only, used subset): `s32strm.h`, `s32std.h`,
  `s32file.h`, `s32mem.h`, `estor.h`, `bautils.h`,
  `barsc.h`, `barsread.h`, `graphics/shaperparams.h`, `OpenSystemTrace.h`.
  These are ESTOR/BAFL/OST SDK headers, absent by design (closed
  components), not modified copies of anything in the tree. The font-store
  headers are no longer substitutes: `inc/fntstore.h`, `inc/openfont.h` and
  `inc/linkedfonts.h` casefold-link the genuine textandloc fontstore headers,
  so client references mangle to the exact `fntstr2U.def` names.
* **link-only bodies**: `estor_stub.cpp`, `bafl_stub.cpp`
  (streams, stores, resource files). They `Leave(KErrNotSupported)`
  or answer structurally; none pretends to serialise, rasterise or read files.
* **FNTSTR gap thunks**: `fntstr_gap.cpp` — FNTSTR.DLL (built by
  `genuine/fonts/fntstr/build_fntstr.py` from the genuine textandloc
  fontstore) is the external font-store provider: the old local
  `fntstore_stub.cpp` substitute is retired and the IAT binds fntstr2U.def
  ordinals directly. A small def drift remains between the prototypes fbscli
  was compiled against and the def's export list (TInt vs scoped-enum
  SetBaselineShift/SetScalingOption, const& vs non-const& linked-typeface
  Add methods, implicit TAlgStyle copy ctor / TLinkedTypefaceSpecificationArgs
  default ctor, TUint vs TInt GetCharacterData code). `fntstr_gap.cpp` carries
  those legacy mangled names as asm labels and forwards each to the genuine
  FNTSTR entry point; nothing is re-implemented.
* **port glue**: `port_shims.cpp` — operator new/delete over a static arena (the
  port installs no per-thread RAllocator; same approach as EWSRV), `Dll::Tls`,
  `HAL::Get`, the `RFs`/`RFile`/`TParse`/`TDriveUnit`/`CDir` subset, and the
  `E32MissingExportTrap` panic.

## Remaining blockers

* Only structural validation so far: nothing loads these DLLs. `variant/e32load.cpp`
  resolves imports per named DLL (chunk 1) but there is still no `FBSERV`/`WSERV`
  to host them, so runtime behaviour is unproven.
* Fonts: the font-store API is the genuine FNTSTR.DLL, but ESTOR is still
  stubbed, so FNTBODY (.gdr) file loading leaves KErrNotSupported, and a
  rasteriser is still needed for open-font rendering; bitmap/stream paths
  need ESTOR; printing needs BAFL/PDR. The def-drift thunks above cover the
  handful of legacy call sites; everything else binds genuine fntstr2U.def
  ordinals.
* `SCDV.DLL` and `SGDRAWABLE`/`SGRESOURCE` (the `scdv` and `sg` providers) are
  not built here; bitgdi/fbscli imports into them stay unresolved until those
  components are ported.
