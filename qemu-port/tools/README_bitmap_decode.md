# decode_symbian_bitmap.py

Python 3 CLI that parses Symbian **MBM** (multi-bitmap file store) and
**MIF** (Avkon multi-icon) containers into individual PNG images, with a
per-image report (index, size, display mode, compression, offsets).

No third-party dependencies (PNGs are written with `zlib` + `struct`).

## Usage

```
python3 decode_symbian_bitmap.py [-o OUTDIR] [--list] [--scan] [-q] FILE [FILE...]
```

| option | meaning |
|---|---|
| `-o, --out DIR` | output directory for PNGs (default: `<input dir>/<stem>_decoded/`) |
| `--list` | report metadata only, do not write PNGs |
| `--scan` | brute-scan MIFs for embedded icon sections (automatic for MIF v3) |
| `-q` | suppress per-image chatter (errors still print) |

Exit code 0 when every entry decoded or was a legitimately skipped vector
icon; 1 if any error occurred.

## Formats decoded

- **MBM** (bmconv): 16-byte checked-uid store header (`0x10000037`,
  `0x10000042`), root stream id at offset 16, root stream = count +
  absolute stream offsets, each stream = 40-byte `SEpocBitmapHeader`
  (size, struct size, size in px/twips, bpp, color, palette entries,
  compression) + pixel data. Stream offsets are absolute file offsets
  (Symbian direct-file-store layout, `TStreamId` = byte offset).
- **MIF** (mifconv): file header
  `{uid 0x34232342, version, arrayOffset, arrayLength}`.
  Versions 1-2 carry an offset table of `{offset, length}` elements;
  `offset <= 0` references bitmap id `-offset` in the companion `.mbm`
  (same name, same directory), `offset > 0` points at a `TMifIconHeader`
  (`C##4`) section inside the MIF. Version 3 (e.g. the S60 skin MIFs)
  stores the offset table in a separate index DLL
  (`<uid>.dll`, e.g. `101f84b9.dll`); those files are handled by
  brute-scanning for embedded icon sections instead.

Pixel formats: `EGray2/4/16/256`, `EColor16`, `EColor256` (fixed Symbian
palettes from `rgbarray.h`), `EColor4K`, `EColor64K`, `EColor16M`,
`EColor16MU`, `EColor16MA`, `EColor16MAP` (pre-multiplied alpha is
un-premultiplied). All PNGs are written as 8-bit RGBA.

Compression (file-level, per `SEpocBitmapHeader::iCompression`):
byte-RLE (1), 12-bit (2), 16-bit (3), 24-bit (4), 32U (5) and 32A (6)
RLE schemes are decompressed, exactly as in
`CBitwiseBitmap::DoDecompress*` (fbs `BITCOMP.CPP`).

## Output

Each decoded bitmap becomes `<stem>_<NN>.png`
(`<stem>_<NN>_mbm<N>.png` for MIF entries that reference the companion
MBM; `<stem>_<NN>_<M>.png` for multiple sub-bitmaps inside one icon).
Per image the tool prints index, source kind, dimensions, display mode,
compression, stream/icon offset in the container, and the PNG file name.

## Limitations

- SVG/NVG/NGA icons embedded in MIFs are reported (with their type,
  depth, mask depth and offset) but **not** rasterised — they are
  vectors rendered at runtime by the device's SVG engine.
- MIF v3 offset tables require the index DLL (e.g. `101f84b9.dll`);
  without it only embedded icons found by scanning are reported.
- File-level palettes (`paletteEntries != 0`) and proprietary/extended
  bitmaps (`EProprietaryCompression`) are rejected.
- MBMs embedded at a non-zero offset inside other files (the
  `aFileOffset` variant of `CFbsBitmap::ConstructL`) are not handled.
- 1/2/4 bpp pixel order is MSB-first within each byte, matching
  `CBitwiseBitmap::GetScanLine` layout.

## Format references (read-only sources)

- `oss.FCL.sf.os.graphics/fbs/fontandbitmapserver/sfbs/BITBMP.CPP`
  (`SEpocBitmapHeader`, `ByteWidth`, `DisplayMode(bpp, color)`,
  direct-stream loading)
- `oss.FCL.sf.os.graphics/fbs/fontandbitmapserver/sfbs/BITCOMP.CPP`
  (RLE decompressors)
- `oss.FCL.sf.os.graphics/graphicstools/gdi_tools/bmconv/PBMCOMP.CPP`
  (MBM file writer: header, head stream, offsets)
- `oss.FCL.sf.mw.uiresources/uigraphics/AknIcon/inc/AknIconLoader.h`
  and `src/AknIconLoader.cpp` (MIF header/icon structs and semantics)
- `oss.FCL.sf.os.persistentdata/persistentstorage/store` (direct file
  store: `TCheckedUid` header, stream ids as offsets)
- `oss.FCL.sf.os.graphics/graphicsdevice/colourpalette/src/rgbarray.h`
  (16/256-colour palettes)
