#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Decode Symbian MBM / MIF multi-bitmap files into individual PNG images.

Containers
  MBM  Symbian multi-bitmap file (bmconv): 16-byte checked-uid store header,
       root stream id at offset 16, root stream = count + absolute file
       offsets, each stream = SEpocBitmapHeader (40 bytes) + pixel data.
  MIF  Avkon multi-icon file (mifconv): file header
       {uid 0x34232342, version, arrayOffset, arrayLength}; for version 1-2
       an offset table of {offset, length} elements follows at arrayOffset.
       offset <= 0 references bitmap id -offset in the companion .mbm file;
       offset > 0 points at a TMifIconHeader section inside the MIF.
       Version 3 keeps the table in a separate index DLL (not decoded here);
       embedded icon sections can still be found by scanning (--scan, and
       automatically for version 3 files).

Pixel formats: EGray2/4/16/256, EColor16, EColor256, EColor4K, EColor64K,
EColor16M, EColor16MU, EColor16MA, EColor16MAP.
RLE file compression 1-6 (byte / 12 / 16 / 24 / 32U / 32A bit) is
decompressed. Embedded SVG/NVG icons are reported but not rasterised.

Format references (read-only Symbian sources):
  oss.FCL.sf.os.graphics       fbs/fontandbitmapserver/sfbs/BITBMP.CPP
                               fbs/fontandbitmapserver/sfbs/BITCOMP.CPP
                               graphicstools/gdi_tools/bmconv/PBMCOMP.CPP
  oss.FCL.sf.mw.uiresources    uigraphics/AknIcon/inc/AknIconLoader.h
  oss.FCL.sf.os.persistentdata persistentstorage/store (direct store layout)
  oss.FCL.sf.os.graphics       graphicsdeviceinterface/colourpalette (palettes)
"""

import argparse
import os
import struct
import sys
import zlib

MBM_UID1 = 0x10000037        # KWriteOnceFileStoreUid (direct store layout)
MBM_UID2 = 0x10000042        # KMultiBitmapFileImageUid
MBM_CHECKSUM = 0x47396439    # KMultiBitmapFileImageChecksum
MIF_FILE_UID = 0x34232342    # KUidAvkonMultiFile ("B##4")
MIF_ICON_UID = 0x34232343    # KUidAvkonMultiIcon ("C##4")
SEPOC_SIZE = 40              # sizeof(SEpocBitmapHeader)

COMP_NAMES = {
    0: "none", 1: "byteRLE", 2: "12bitRLE", 3: "16bitRLE",
    4: "24bitRLE", 5: "32bitU-RLE", 6: "32bitA-RLE",
    7: "generic-palette", 8: "proprietary",
}
ICON_TYPE_NAMES = {0: "bmp", 1: "svg", 2: "nvg", 3: "nga"}

# TRgb value layout is 0x00BBGGRR (red in the low byte).  Tables from
# graphics/graphicsdeviceinterface/colourpalette/src/rgbarray.h.
COLOR16_ARRAY = [
    0x00000000, 0x00555555, 0x00000080, 0x00008080,
    0x00008000, 0x000000ff, 0x0000ffff, 0x0000ff00,
    0x00ff00ff, 0x00ff0000, 0x00ffff00, 0x00800080,
    0x00800000, 0x00808000, 0x00aaaaaa, 0x00ffffff,
]

COLOR256_ARRAY = [
    0x00000000, 0x00000033, 0x00000066, 0x00000099,
    0x000000cc, 0x000000ff, 0x00003300, 0x00003333,
    0x00003366, 0x00003399, 0x000033cc, 0x000033ff,
    0x00006600, 0x00006633, 0x00006666, 0x00006699,
    0x000066cc, 0x000066ff, 0x00009900, 0x00009933,
    0x00009966, 0x00009999, 0x000099cc, 0x000099ff,
    0x0000cc00, 0x0000cc33, 0x0000cc66, 0x0000cc99,
    0x0000cccc, 0x0000ccff, 0x0000ff00, 0x0000ff33,
    0x0000ff66, 0x0000ff99, 0x0000ffcc, 0x0000ffff,
    0x00330000, 0x00330033, 0x00330066, 0x00330099,
    0x003300cc, 0x003300ff, 0x00333300, 0x00333333,
    0x00333366, 0x00333399, 0x003333cc, 0x003333ff,
    0x00336600, 0x00336633, 0x00336666, 0x00336699,
    0x003366cc, 0x003366ff, 0x00339900, 0x00339933,
    0x00339966, 0x00339999, 0x003399cc, 0x003399ff,
    0x0033cc00, 0x0033cc33, 0x0033cc66, 0x0033cc99,
    0x0033cccc, 0x0033ccff, 0x0033ff00, 0x0033ff33,
    0x0033ff66, 0x0033ff99, 0x0033ffcc, 0x0033ffff,
    0x00660000, 0x00660033, 0x00660066, 0x00660099,
    0x006600cc, 0x006600ff, 0x00663300, 0x00663333,
    0x00663366, 0x00663399, 0x006633cc, 0x006633ff,
    0x00666600, 0x00666633, 0x00666666, 0x00666699,
    0x006666cc, 0x006666ff, 0x00669900, 0x00669933,
    0x00669966, 0x00669999, 0x006699cc, 0x006699ff,
    0x0066cc00, 0x0066cc33, 0x0066cc66, 0x0066cc99,
    0x0066cccc, 0x0066ccff, 0x0066ff00, 0x0066ff33,
    0x0066ff66, 0x0066ff99, 0x0066ffcc, 0x0066ffff,
    0x00111111, 0x00222222, 0x00444444, 0x00555555,
    0x00777777, 0x00000011, 0x00000022, 0x00000044,
    0x00000055, 0x00000077, 0x00001100, 0x00002200,
    0x00004400, 0x00005500, 0x00007700, 0x00110000,
    0x00220000, 0x00440000, 0x00550000, 0x00770000,
    0x00880000, 0x00aa0000, 0x00bb0000, 0x00dd0000,
    0x00ee0000, 0x00008800, 0x0000aa00, 0x0000bb00,
    0x0000dd00, 0x0000ee00, 0x00000088, 0x000000aa,
    0x000000bb, 0x000000dd, 0x000000ee, 0x00888888,
    0x00aaaaaa, 0x00bbbbbb, 0x00dddddd, 0x00eeeeee,
    0x00990000, 0x00990033, 0x00990066, 0x00990099,
    0x009900cc, 0x009900ff, 0x00993300, 0x00993333,
    0x00993366, 0x00993399, 0x009933cc, 0x009933ff,
    0x00996600, 0x00996633, 0x00996666, 0x00996699,
    0x009966cc, 0x009966ff, 0x00999900, 0x00999933,
    0x00999966, 0x00999999, 0x009999cc, 0x009999ff,
    0x0099cc00, 0x0099cc33, 0x0099cc66, 0x0099cc99,
    0x0099cccc, 0x0099ccff, 0x0099ff00, 0x0099ff33,
    0x0099ff66, 0x0099ff99, 0x0099ffcc, 0x0099ffff,
    0x00cc0000, 0x00cc0033, 0x00cc0066, 0x00cc0099,
    0x00cc00cc, 0x00cc00ff, 0x00cc3300, 0x00cc3333,
    0x00cc3366, 0x00cc3399, 0x00cc33cc, 0x00cc33ff,
    0x00cc6600, 0x00cc6633, 0x00cc6666, 0x00cc6699,
    0x00cc66cc, 0x00cc66ff, 0x00cc9900, 0x00cc9933,
    0x00cc9966, 0x00cc9999, 0x00cc99cc, 0x00cc99ff,
    0x00cccc00, 0x00cccc33, 0x00cccc66, 0x00cccc99,
    0x00cccccc, 0x00ccccff, 0x00ccff00, 0x00ccff33,
    0x00ccff66, 0x00ccff99, 0x00ccffcc, 0x00ccffff,
    0x00ff0000, 0x00ff0033, 0x00ff0066, 0x00ff0099,
    0x00ff00cc, 0x00ff00ff, 0x00ff3300, 0x00ff3333,
    0x00ff3366, 0x00ff3399, 0x00ff33cc, 0x00ff33ff,
    0x00ff6600, 0x00ff6633, 0x00ff6666, 0x00ff6699,
    0x00ff66cc, 0x00ff66ff, 0x00ff9900, 0x00ff9933,
    0x00ff9966, 0x00ff9999, 0x00ff99cc, 0x00ff99ff,
    0x00ffcc00, 0x00ffcc33, 0x00ffcc66, 0x00ffcc99,
    0x00ffcccc, 0x00ffccff, 0x00ffff00, 0x00ffff33,
    0x00ffff66, 0x00ffff99, 0x00ffffcc, 0x00ffffff,
]

# (bpp, color) -> display mode, matching CBitwiseBitmap::DisplayMode().
DISPLAY_MODES = {
    (1, 0): "EGray2", (2, 0): "EGray4",
    (4, 0): "EGray16", (8, 0): "EGray256",
    (4, 1): "EColor16", (8, 1): "EColor256",
    (12, 1): "EColor4K", (16, 1): "EColor64K",
    (24, 1): "EColor16M", (32, 1): "EColor16MU",
    (32, 2): "EColor16MA", (32, 3): "EColor16MAP",
}


class FormatError(Exception):
    pass


def byte_width(width, bpp):
    """Scanline stride in bytes (CBitwiseBitmap::ByteWidth)."""
    if bpp == 1:
        ww = (width + 31) // 32
    elif bpp == 2:
        ww = (width + 15) // 16
    elif bpp == 4:
        ww = (width + 7) // 8
    elif bpp == 8:
        ww = (width + 3) // 4
    elif bpp in (12, 16):
        ww = (width + 1) // 2
    elif bpp == 24:
        ww = ((width * 3 + 11) // 12) * 3
    elif bpp == 32:
        ww = width
    else:
        raise FormatError("unsupported bpp %d" % bpp)
    return ww * 4


def display_mode(bpp, color):
    return DISPLAY_MODES.get((bpp, color))


# ---------------- RLE decompression (BITCOMP.CPP) ----------------

def rle_units(src, out_bytes, unit):
    """Fixed-size-unit RLE. lead >= 0: repeat the next unit (lead+1) times;
    lead < 0: copy -lead literal units. Fills at most out_bytes bytes."""
    out = bytearray()
    pos, end = 0, len(src)
    while pos < end and len(out) < out_bytes:
        lead = struct.unpack_from("<b", src, pos)[0]
        pos += 1
        if lead >= 0:
            count = lead + 1
            count = min(count, (out_bytes - len(out)) // unit)
            if pos + unit > end:
                break
            out += src[pos:pos + unit] * count
            pos += unit
        else:
            take = min(-lead, (out_bytes - len(out)) // unit)
            take_bytes = take * unit
            out += src[pos:pos + take_bytes]
            pos += take_bytes
    return bytes(out)


def decompress_twelve_bit(src, out_bytes):
    out = bytearray()
    pos, end = 0, len(src) - (len(src) % 2)
    while pos + 2 <= end and len(out) < out_bytes:
        v = struct.unpack_from("<H", src, pos)[0]
        pos += 2
        count = min((v >> 12) + 1, (out_bytes - len(out)) // 2)
        out += struct.pack("<H", v & 0x0FFF) * count
    return bytes(out)


def decompress(comp, data, width, height, bpp):
    out_bytes = byte_width(width, bpp) * height
    if comp == 0:
        if len(data) < out_bytes:
            raise FormatError("bitmap data truncated (%d < %d bytes)"
                              % (len(data), out_bytes))
        return data[:out_bytes]
    if comp == 2:
        return decompress_twelve_bit(data, out_bytes)
    if comp == 5:  # 32bitU: 3-byte units expanded to BGRA(0xff)
        raw = rle_units(data, (out_bytes // 4) * 3, 3)
        out = bytearray(out_bytes)
        for i in range(len(raw) // 3):
            out[i*4:i*4+4] = bytes((raw[i*3], raw[i*3+1], raw[i*3+2], 0xFF))
        return bytes(out)
    if comp in (1, 3, 4, 6):
        unit = {1: 1, 3: 2, 4: 3, 6: 4}[comp]
        return rle_units(data, out_bytes, unit)
    raise FormatError("unsupported compression %d (%s)"
                      % (comp, COMP_NAMES.get(comp, "?")))


# ---------------- pixel conversion ----------------

def _x5(v):
    return (v << 3) | (v >> 2)

def _x4(v):
    return v * 17

def to_rgba(data, width, height, bpp, color):
    mode = display_mode(bpp, color)
    if mode is None:
        raise FormatError("unsupported mode (bpp=%d, color=%d)" % (bpp, color))
    stride = byte_width(width, bpp)
    rgba = bytearray(width * height * 4)

    if mode == "EGray2":
        for y in range(height):
            row = data[y*stride:]
            for x in range(width):
                v = 0xFF if (row[x >> 3] >> (x & 7)) & 1 else 0
                rgba[(y*width+x)*4:(y*width+x)*4+3] = bytes((v, v, v))
    elif mode in ("EGray4", "EGray16", "EGray256", "EColor16", "EColor256"):
        if mode == "EGray4":
            bits, mult, pal = 2, 85, None
        elif mode == "EGray16":
            bits, mult, pal = 4, 17, None
        elif mode == "EGray256":
            bits, mult, pal = 8, 1, None
        elif mode == "EColor16":
            bits, mult, pal = 4, 0, COLOR16_ARRAY
        else:
            bits, mult, pal = 8, 0, COLOR256_ARRAY
        per = 8 // bits
        mask = (1 << bits) - 1
        for y in range(height):
            row = data[y*stride:]
            for x in range(width):
                b = row[x // per]
                idx = (b >> (bits * (per - 1 - (x % per)))) & mask
                if pal is not None:
                    v = pal[idx]
                    r, g, bl = v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF
                else:
                    r = g = bl = idx * mult
                i = (y*width + x) * 4
                rgba[i:i+4] = bytes((r, g, bl, 0xFF))
    elif mode == "EColor4K":
        for y in range(height):
            row = data[y*stride:]
            for x in range(width):
                v = row[2*x] | (row[2*x+1] << 8)
                i = (y*width+x) * 4
                rgba[i:i+4] = bytes((_x4(v & 15), _x4((v >> 4) & 15),
                                     _x4((v >> 8) & 15), 0xFF))
    elif mode == "EColor64K":
        for y in range(height):
            row = data[y*stride:]
            for x in range(width):
                v = row[2*x] | (row[2*x+1] << 8)
                r = _x5(v & 0x1F)
                g6 = (v >> 5) & 0x3F
                g = (g6 << 2) | (g6 >> 4)
                b = _x5((v >> 11) & 0x1F)
                i = (y*width+x) * 4
                rgba[i:i+4] = bytes((r, g, b, 0xFF))
    elif mode == "EColor16M":
        for y in range(height):
            row = data[y*stride:]
            for x in range(width):
                i = (y*width+x) * 4
                rgba[i:i+4] = bytes((row[3*x], row[3*x+1], row[3*x+2], 0xFF))
    else:  # 32 bpp: bytes R,G,B,A; MAP is premultiplied
        pm = (mode == "EColor16MAP")
        for y in range(height):
            row = data[y*stride:]
            for x in range(width):
                r, g, b, a = row[4*x:4*x+4]
                if pm and a:
                    r = min(255, r * 255 // a)
                    g = min(255, g * 255 // a)
                    b = min(255, b * 255 // a)
                i = (y*width+x) * 4
                rgba[i:i+4] = bytes((r, g, b, a))
    return bytes(rgba)


# ---------------- PNG output ----------------

def write_png(path, width, height, rgba):
    def chunk(tag, payload):
        body = tag + payload
        return struct.pack(">I", len(payload)) + body + \
            struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    stride = width * 4
    raw = b"".join(b"\x00" + rgba[y*stride:(y+1)*stride]
                   for y in range(height))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", ihdr))
        f.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        f.write(chunk(b"IEND", b""))


# ---------------- bitmap stream parsing ----------------

def parse_bitmap_stream(buf, off):
    """Parse one SEpocBitmapHeader stream at buf[off]. Returns dict."""
    if off + SEPOC_SIZE > len(buf):
        raise FormatError("stream offset %d outside data" % off)
    (bitmap_size, struct_size, w, h, tw, th, bpp, color, pal_entries,
     comp) = struct.unpack_from("<IIiiiiIIII", buf, off)
    if struct_size != SEPOC_SIZE:
        raise FormatError("bad struct size %d" % struct_size)
    if w <= 0 or h > 0x100000 or w > 0x100000:
        raise FormatError("bad dimensions %dx%d" % (w, h))
    if pal_entries:
        raise FormatError("file-level palettes not supported (%d entries)"
                          % pal_entries)
    if bpp not in (1, 2, 4, 8, 12, 16, 24, 32):
        raise FormatError("unsupported bpp %d" % bpp)
    if off + bitmap_size > len(buf) + 8 or bitmap_size < SEPOC_SIZE:
        raise FormatError("bitmap size %d overruns data" % bitmap_size)
    return {
        "offset": off, "bitmap_size": bitmap_size, "w": w, "h": h,
        "twips": (tw, th), "bpp": bpp, "color": color, "compression": comp,
        "data_offset": off + SEPOC_SIZE,
        "data": buf[off + SEPOC_SIZE: off + bitmap_size],
    }


def decode_bitmap(buf, off):
    """Decode one bitmap stream -> (meta, rgba) or (meta, error string)."""
    try:
        h = parse_bitmap_stream(buf, off)
    except FormatError as exc:
        return {"offset": off}, str(exc)
    meta = {
        "offset": off, "data_offset": h["data_offset"],
        "w": h["w"], "h": h["h"], "bpp": h["bpp"],
        "mode": display_mode(h["bpp"], h["color"]),
        "comp": COMP_NAMES.get(h["compression"], "?"),
        "bitmap_size": h["bitmap_size"],
    }
    if meta["mode"] is None:
        return meta, "unsupported mode (bpp=%d color=%d)" % (h["bpp"], h["color"])
    try:
        raw = decompress(h["compression"], h["data"], h["w"], h["h"], h["bpp"])
        return meta, to_rgba(raw, h["w"], h["h"], h["bpp"], h["color"])
    except FormatError as exc:
        return meta, str(exc)

# ---------------- containers ----------------

def parse_mbm(data):
    if len(data) < 20:
        raise FormatError("too small for MBM")
    u1, u2 = struct.unpack_from("<II", data, 0)
    if u1 != MBM_UID1:
        raise FormatError("not an MBM (uid1 0x%08x)" % u1)
    if u2 != MBM_UID2:
        raise FormatError("not an MBM (uid2 0x%08x)" % u2)
    check = struct.unpack_from("<I", data, 12)[0]
    if check != MBM_CHECKSUM:
        print("warning: MBM checksum 0x%08x != expected 0x%08x"
              % (check, MBM_CHECKSUM), file=sys.stderr)
    root, = struct.unpack_from("<I", data, 16)
    if root + 4 > len(data):
        raise FormatError("root stream offset %d out of range" % root)
    count, = struct.unpack_from("<i", data, root)
    if count < 0 or root + 4 + 4 * count > len(data):
        raise FormatError("bad bitmap count %d" % count)
    offsets = struct.unpack_from("<%dI" % count, data, root + 4)
    return count, offsets


def decode_mbm(data):
    """Yield (index, meta, result) where result = rgba bytes or error string."""
    count, offsets = parse_mbm(data)
    for i, off in enumerate(offsets):
        meta, res = decode_bitmap(data, off)
        meta["container"] = "MBM"
        meta["index"] = i
        meta["source"] = "bitmap"
        yield i, meta, res


def parse_mif_header(data):
    if len(data) < 16:
        raise FormatError("too small for MIF")
    uid, version, arr_off, arr_len = struct.unpack_from("<IIII", data)
    if uid != MIF_FILE_UID:
        raise FormatError("not a MIF (uid 0x%08x)" % uid)
    if not 1 <= version <= 3:
        raise FormatError("unsupported MIF version %d" % version)
    hdr = {"version": version, "arr_off": arr_off, "arr_len": arr_len}
    if version >= 3 and len(data) >= 20:
        hdr["index_dll_uid"] = struct.unpack_from("<I", data, 16)[0]
    return hdr


def parse_icon_header(data, off):
    _, version, data_off, dlen, typ, depth, anim, maskd = \
        struct.unpack_from("<IIIIIIII", data, off)
    return {"offset": off, "version": version, "data_off": data_off,
            "length": dlen, "type": typ, "depth": depth,
            "animated": anim, "mask_depth": maskd}


def scan_icon_headers(data):
    """Find embedded TMifIconHeader sections by magic."""
    found, pos = [], 0
    magic = struct.pack("<I", MIF_ICON_UID)
    while True:
        j = data.find(magic, pos)
        if j < 0 or j + 32 > len(data):
            break
        _, version, doff, dlen, _, _, _, _ = struct.unpack_from("<IIIIIIII", data, j)
        if version == 1 and doff == 32 and 0 < dlen <= len(data) - j - 32:
            found.append(j)
        pos = j + 4
    return found


def decode_mif(path, data, opts, mbm_cache):
    """Yield (id, meta, result) for each MIF entry."""
    hdr = parse_mif_header(data)
    meta0 = {"container": "MIF", "version": hdr["version"]}

    def mbm_bitmap(mbm_id):
        mbm_path = os.path.splitext(path)[0] + ".mbm"
        if not os.path.exists(mbm_path):
            return {"mbm_id": mbm_id}, "companion MBM not found: %s" % \
                os.path.basename(mbm_path)
        if mbm_path not in mbm_cache:
            try:
                with open(mbm_path, "rb") as f:
                    mdata = f.read()
                mbm_cache[mbm_path] = (mdata, parse_mbm(mdata))
            except (OSError, FormatError) as exc:
                mbm_cache[mbm_path] = (None, exc)
        mdata, parsed = mbm_cache[mbm_path]
        if isinstance(parsed, Exception):
            return {"mbm_id": mbm_id}, "companion MBM unreadable: %s" % parsed
        count, offsets = parsed
        if mbm_id >= count:
            return {"mbm_id": mbm_id}, "MBM id %d out of range (%d bitmaps)" \
                % (mbm_id, len(offsets))
        meta, res = decode_bitmap(mdata, offsets[mbm_id])
        meta["mbm_id"] = mbm_id
        return meta, res

    def icon_entry(idx, icon_off):
        icon = parse_icon_header(data, icon_off)
        if icon["type"] != 0:
            kind = ICON_TYPE_NAMES.get(icon["type"], "?%d" % icon["type"])
            meta = dict(meta0, index=idx, source=kind,
                        icon_offset=icon_off, depth=icon["depth"],
                        mask_depth=icon["mask_depth"],
                        data_length=icon["length"])
            return meta, "%s icon (not rasterised)" % kind
        payload = data[icon_off + 32: icon_off + 32 + icon["length"]]
        pos, sub, results = 0, 0, []
        while pos + SEPOC_SIZE <= len(payload):
            try:
                bh = parse_bitmap_stream(payload, pos)
            except FormatError:
                break
            meta, res = decode_bitmap(payload, pos)
            meta["container"] = "MIF"
            meta["index"] = (idx, sub)
            meta["source"] = "bmp-icon"
            meta["icon_offset"] = icon_off
            results.append((meta, res))
            pos += bh["bitmap_size"]
            sub += 1
        if not results:
            return dict(meta0, index=idx, source="bmp-icon",
                        icon_offset=icon_off), "unparseable bitmap payload"
        return results

    yielded = False
    if hdr["version"] <= 2 and not opts.scan:
        arr_off, n = hdr["arr_off"], hdr["arr_len"]
        for i in range(n):
            pos = arr_off + 8 * i
            if pos + 8 > len(data):
                break
            off, length = struct.unpack_from("<ii", data, pos)
            if off <= 0:
                meta, res = mbm_bitmap(-off)
                meta["container"] = "MIF"
                meta["index"] = i
                meta["source"] = meta.get("source", "mbm-ref")
                yield i, meta, res
            else:
                out = icon_entry(i, off)
                if isinstance(out, tuple):
                    yield i, out[0], out[1]
                else:
                    for meta, res in out:
                        yield meta["index"], meta, res
            yielded = True
    if not yielded or opts.scan or hdr["version"] >= 3:
        if hdr["version"] >= 3 and not yielded:
            print("  (MIF v3: offsets in index DLL 0x%08x.dll - scanning "
                  "embedded icons instead)"
                  % hdr.get("index_dll_uid", 0), file=sys.stderr)
        for seq, off in enumerate(scan_icon_headers(data)):
            out = icon_entry(seq, off)
            if isinstance(out, tuple):
                yield out[0]["index"], out[0], out[1]
            else:
                for meta, res in out:
                    yield meta["index"], meta, res
            yielded = True
    if not yielded:
        raise FormatError("no decodable entries found")


# ---------------- CLI ----------------

def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Decode Symbian MBM/MIF multi-bitmap files to PNGs.")
    ap.add_argument("files", nargs="+", help="MBM or MIF file(s)")
    ap.add_argument("-o", "--out", metavar="DIR",
                    help="output directory for PNGs (default: "
                         "<input dir>/<stem>_decoded/)")
    ap.add_argument("--list", action="store_true",
                    help="report metadata only; do not write PNGs")
    ap.add_argument("--scan", action="store_true",
                    help="also brute-scan MIFs for embedded icon sections")
    ap.add_argument("-q", "--quiet", action="store_true",
                    help="suppress per-image chatter")
    opts = ap.parse_args(argv)

    decoded = skipped = failed = 0
    mbm_cache = {}
    for path in opts.files:
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError as exc:
            print("ERROR: %s: %s" % (path, exc))
            failed += 1
            continue
        head = struct.unpack_from("<I", data, 0)[0] if len(data) >= 4 else 0
        try:
            if head == MBM_UID1:
                results = list(decode_mbm(data))
            elif head == MIF_FILE_UID:
                results = list(decode_mif(path, data, opts, mbm_cache))
            else:
                raise FormatError("unknown container (uid 0x%08x)" % head)
        except (FormatError, struct.error) as exc:
            print("ERROR: %s: %s" % (path, exc))
            failed += 1
            continue

        stem = os.path.splitext(os.path.basename(path))[0]
        outdir = opts.out or os.path.join(os.path.dirname(os.path.abspath(path)),
                                          stem + "_decoded")
        if not opts.list:
            os.makedirs(outdir, exist_ok=True)
        if not opts.quiet:
            print("== %s (%d entries)" % (path, len(results)))
        for idx, meta, res in results:
            key = ("%02d_%d" % idx) if isinstance(idx, tuple) else "%02d" % idx
            if isinstance(res, bytes):
                status, out_path = "OK", None
                if not opts.list:
                    suffix = ("_mbm%d" % meta["mbm_id"]) if "mbm_id" in meta else ""
                    out_path = os.path.join(
                        outdir, "%s_%s%s.png" % (stem, key, suffix))
                    try:
                        write_png(out_path, meta["w"], meta["h"], res)
                    except (OSError, KeyError) as exc:
                        status, out_path = "ERROR", None
                        res = "PNG write failed: %s" % exc
                decoded += 1
            elif isinstance(res, str) and "not rasterised" in res:
                status, out_path = "SKIP", None
                skipped += 1
            else:
                status, out_path = "ERROR", None
                failed += 1
            dims = ("%dx%d" % (meta["w"], meta["h"])) if "w" in meta else "-"
            mode = meta.get("mode", "-")
            off = meta.get("offset", meta.get("icon_offset", "-"))
            comp = meta.get("comp", "-")
            src = meta.get("source", "bitmap")
            line = "  [%s] %-9s %-10s %-9s comp=%-8s off=%-8s %s" % (
                key, src, dims, mode, comp, off,
                (os.path.basename(out_path) if out_path else ""))
            if res is not None and not isinstance(res, bytes):
                line += "  (%s: %s)" % (status, res)
            if not opts.quiet or status == "ERROR":
                print(line)

    print("\n%d decoded, %d skipped (SVG/vector), %d errors"
          % (decoded, skipped, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
