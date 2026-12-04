# rom_extract.py — Symbian ROM / RPKG extractor

Lists and extracts files from Symbian core ROM images (XIP, `TRomHeader`
format) and from Nokia RPKG containers, as found in Nokia firmware dumps
(e.g. `SYM.ROM` + `SYM.RPKG` pairs).

## Usage

    # list the 2161 files in the core ROM
    ./rom_extract.py --list "SYM.ROM"

    # list the 8030 payload records in an RPKG container
    ./rom_extract.py --list "SYM.RPKG"

    # extract everything into one merged tree (no drive prefix)
    ./rom_extract.py --extract "SYM.RPKG" --out rom_out
    ./rom_extract.py --extract "SYM.ROM"  --out rom_out

Options:

- `--list IMAGE` — print file paths (add `--long` for size, attributes and
  linear address).
- `--extract IMAGE --out DIR` — write all files under `DIR`, mapping ROM
  paths (`Z:\sys\bin\...`) to `DIR/sys/bin/...`.
- `--filter SUBSTR` — only entries whose path contains SUBSTR
  (case-insensitive), for both list and extract.
- `--prefix PFX` — additionally strip this prefix (e.g. `z:`) from paths.

## Supported formats

**Core ROM (`TRomHeader`)** — validated against the Nokia 5800 (S60v5)
`SYM.ROM` (base 0x80000000, 40 MiB declared size):

```
offset 0x00  iJump[124]            bootstrap code
offset 0x7C  iRestartVector
offset 0x80  iTime                 build time (microseconds, TTime epoch)
offset 0x8C  iRomBase              ROM linear base (0x80000000)
offset 0x90  iRomSize
offset 0x94  iRomRootDirectoryList -> TRomRootDirectoryList
```

The directory tree is walked from `TRomRootDirectoryList` through
`TRootDirInfo` nodes into `TRomDir`/`TRomEntry` structures; file data lives
in-place at `iAddressLin - iRomBase` (XIP, uncompressed).

**RPKG container** — 24-byte header (UTF-32LE `"RPKG"` magic, record count at
0x14, build `TTime` at 0x20), followed by strictly contiguous records:

```
u32 record type (observed 1; 0x81 on some executables)
u32 flags       (observed 0)
u64 TTime       (build time)
u32 name_length (UTF-16 chars)
u32 attributes
utf-16le name (name_length chars)
u32 size
u32 extra       (observed 0)
data  (size bytes)
```

All 8030 records in the 5800 `SYM.RPKG` (134,540,934 bytes) walk cleanly from
offset 0x18 to exactly end-of-file.

## Verified against the 5800 dump

- `--list SYM.ROM` → 2161 files; extraction produces valid E32 images
  (`file` identifies them as Symbian DLLs, e.g. `Sys/Bin/AknLayout2.dll`).
- `--list SYM.RPKG` → 8030 records; full extraction verified (fonts, skins,
  `sys/bin/*` all land in a merged tree).

## Limitations

- RPKG payloads flagged with type `0x81` are extracted as-is; if any are
  internally compressed, the bytes are stored without decompression (in the
  5800 dump every payload matches its declared size and the E32 payloads are
  plain).
- Compressed (deflate/byte-pair) individual files inside a core ROM are not
  decompressed; the 5800 core ROM contains none.
- ROM-resident executables are dumped in their in-place (relocated) form,
  not rebuilt into standalone `.e32` files.
