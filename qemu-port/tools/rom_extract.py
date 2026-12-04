#!/usr/bin/env python3
"""rom_extract.py - list/extract files from Symbian ROM images (XIP core ROM
and ROFS-style RPKG containers).

Format references (read-only):
  kernelhwsrv/kernel/eka/include/e32rom.h      - TRomHeader, TRomRootDirectoryList,
                                                 TRootDirInfo, TRomDir, TRomDirSortInfo, TRomEntry
  imgtools/romtools/readimage/src/rom_image_reader.cpp
  imgtools/romtools/readimage/src/rofs_image_reader.cpp

Core ROM (e.g. Nokia 5800 SYM.ROM):
  The file starts with TRomHeader at offset 0 (this dump has no separate
  TRomLoaderHeader - the first 124 bytes are TRomHeader::iJump bootstrap code).
  Key header fields (little-endian):
    +0x7c  iRestartVector
    +0x80  iTime            (TInt64, microseconds)
    +0x8c  iRomBase         (linear base of the ROM, e.g. 0x80000000)
    +0x90  iRomSize
    +0x94  iRomRootDirectoryList (linear address of TRomRootDirectoryList)
  TRomRootDirectoryList = { TInt iNumRootDirs; TRootDirInfo[iNumRootDirs] }
  TRootDirInfo          = { TUint iHardwareVariant; TUint32 iAddressLin }
  TRomDir               = { TInt iSize; TRomEntry iEntry[] ... TRomDirSortInfo }
  TRomEntry             = { TInt iSize; TUint32 iAddressLin;
                            TUint8 iAtt; TUint8 iNameLength; TUint16 iName[] }
  File data for an entry lives at file offset (iAddressLin - iRomBase);
  the core ROM is execute-in-place, so entries are stored uncompressed.

RPKG container (e.g. Nokia 5800 SYM.RPKG):
  Header (24 bytes): "R","P","K","G" stored as four UTF-32LE chars,
                     then u32 file count.
  Repeated 4-byte-aligned records:
    u32 1                (record type/flag)
    u32 0
    u64 iTime            (TTime, microseconds, same value as the ROM header)
    u32 name_length      (UTF-16 chars)
    u32 attributes
    UTF-16LE name        (name_length * 2 bytes, e.g. "Z:\\sys\\bin\\x.dll")
    u32 size             (payload size in bytes)
    u32 0
    payload              (size bytes, then padding to a 4-byte boundary)

Usage:
  rom_extract.py --list IMAGE
  rom_extract.py --list IMAGE --long
  rom_extract.py --extract IMAGE --out DIR [--prefix z:] [--filter SUBSTR]
"""

import argparse
import os
import struct
import sys
import time

KEntryAttDir = 0x10          # e32std.h KEntryAttDir
KEntryAttHidden = 0x0008
KEntryAttSystem = 0x0004
KEntryAttReadOnly = 0x0001

# ROM header field offsets (this build of e32rom.h: iJump[124], iRestartVector,
# iTime, iTimeHi, iRomBase, iRomSize, iRomRootDirectoryList, ...)
OFF_RESTART_VECTOR = 0x7C
OFF_TIME = 0x80
OFF_TIME_HI = 0x88
OFF_ROM_BASE = 0x8C
OFF_ROM_SIZE = 0x90
OFF_ROM_ROOT_DIR_LIST = 0x94


def _ttime_to_str(lo, hi):
    """Format a Symbian TTime (microseconds since year 0) approximately as UTC."""
    try:
        micros = (hi << 32) | lo
        # TTime epoch is nominal year 0; 62135596800 s between year 0 and 1970.
        unix_secs = micros // 1_000_000 - 62135596800
        if 0 < unix_secs < 4102444800:  # 1970..2100
            return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(unix_secs))
    except Exception:
        pass
    return "unknown"


def _align4(n):
    return (n + 3) & ~3


class RomImage:
    """A parsed XIP core ROM (SYM.ROM style)."""

    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        self.path = path
        if len(self.data) < 0x100:
            raise ValueError("file too small to be a Symbian ROM image")
        self.rom_base = struct.unpack_from("<I", self.data, OFF_ROM_BASE)[0]
        self.rom_size = struct.unpack_from("<I", self.data, OFF_ROM_SIZE)[0]
        self.root_dir_list = struct.unpack_from(
            "<I", self.data, OFF_ROM_ROOT_DIR_LIST)[0]
        t_lo, t_hi = struct.unpack_from("<II", self.data, OFF_TIME)
        self.build_time = _ttime_to_str(t_lo, t_hi)
        self.restart_vector = struct.unpack_from(
            "<I", self.data, OFF_RESTART_VECTOR)[0]
        # Sanity: ROM base must look like a linear address and the directory
        # list must fall inside the image.
        if not (0x80000000 <= self.rom_base < 0xFFFFFFFF
                and self._lin_to_off(self.root_dir_list) is not None):
            raise ValueError(
                "not a Symbian core ROM (iRomBase=0x%08x, "
                "iRomRootDirectoryList=0x%08x)" % (self.rom_base, self.root_dir_list))

    def _lin_to_off(self, lin):
        """Linear address -> file offset (XIP: linear - rom_base)."""
        off = lin - self.rom_base
        if 0 <= off < len(self.data):
            return off
        return None

    def _read_dir(self, lin, path, out):
        """Walk one TRomDir; append (path, size, attrs, lin) for files."""
        off = self._lin_to_off(lin)
        if off is None:
            raise ValueError("directory linear address 0x%08x outside image" % lin)
        entries_size = struct.unpack_from("<i", self.data, off)[0]
        entry_off = off + 4
        # TRomDirSortInfo follows the (4-byte aligned) entry block.
        sort_off = entry_off + _align4(entries_size)
        if sort_off + 4 > len(self.data):
            raise ValueError("directory at 0x%08x overruns image" % lin)
        subdir_count, file_count = struct.unpack_from("<HH", self.data, sort_off)
        count = subdir_count + file_count
        pos = entry_off
        for _ in range(count):
            size, addr = struct.unpack_from("<iI", self.data, pos)
            att, name_len = struct.unpack_from("<BB", self.data, pos + 8)
            name = self.data[pos + 10:pos + 10 + 2 * name_len].decode(
                "utf-16-le", errors="replace")
            pos += 10 + 2 * name_len
            pos = _align4(pos - entry_off) + entry_off  # entries are 4-byte aligned
            child = path + "\\" + name if path else name
            if att & KEntryAttDir:
                self._read_dir(addr, child, out)
            else:
                out.append((child, size, att, addr))
        return out

    def files(self):
        """Return a sorted list of (path, size, attrs, linear_addr)."""
        out = []
        off = self._lin_to_off(self.root_dir_list)
        num_roots = struct.unpack_from("<i", self.data, off)[0]
        if not 0 < num_roots <= 64:
            raise ValueError("implausible iNumRootDirs=%d" % num_roots)
        for i in range(num_roots):
            variant, addr = struct.unpack_from(
                "<II", self.data, off + 4 + 8 * i)
            self._read_dir(addr, "", out)
        out.sort()
        return out

    def read_file(self, lin, size):
        off = self._lin_to_off(lin)
        if off is None:
            raise ValueError("file linear address 0x%08x outside image" % lin)
        return self.data[off:off + size]


class RpkgImage:
    """A parsed Nokia RPKG container (ROFS-style file payload)."""

    MAGIC = b"R\x00\x00\x00P\x00\x00\x00K\x00\x00\x00G\x00\x00\x00"

    def __init__(self, path):
        self.path = path
        self.data = None
        self.f = open(path, "rb")
        hdr = self.f.read(24)
        if len(hdr) < 24 or hdr[:16] != self.MAGIC:
            raise ValueError("not an RPKG container (bad magic)")
        self.count = struct.unpack_from("<I", hdr, 20)[0]
        self.build_time = "unknown"

    def _records(self):
        """Yield (name, size, attrs, data_offset); validate the framing.

        Record layout (verified against the 5800 dump):
          u32  record type (observed: 1)
          u32  flags       (observed: 0)
          u64  iTime       (TTime microseconds)
          u32  name_length (UTF-16 chars)
          u32  attributes
          utf-16le name
          u32  size
          u32  extra       (observed: 0)
          data  (size bytes), then the next record starts right after
        """
        f = self.f
        f.seek(0, 2)
        fsize = f.tell()
        pos = 0x18  # header is 24 bytes: magic(16) + count@0x14 + pad@0x18
        seen = 0
        while pos + 24 <= fsize:
            f.seek(pos)
            rec_type, rec_flags = struct.unpack("<II", f.read(8))
            t_lo, t_hi = struct.unpack("<II", f.read(8))
            if self.build_time == "unknown":
                self.build_time = _ttime_to_str(t_lo, t_hi)
            name_len, attrs = struct.unpack("<II", f.read(8))
            if (rec_type & 1) != 1 or not (1 <= name_len <= 512):
                raise ValueError("bad record at 0x%x (type=%d name_length=%d)"
                                 % (pos, rec_type, name_len))
            name = f.read(name_len * 2).decode("utf-16-le", errors="replace")
            size, extra = struct.unpack("<II", f.read(8))
            data_off = pos + 32 + 2 * name_len
            if data_off + size > fsize:
                raise ValueError("record for %s overruns file" % name)
            yield name, size, attrs, data_off
            seen += 1
            # records are strictly contiguous: the next record starts right
            # after this record's payload
            pos = data_off + size
        if seen != self.count:
            sys.stderr.write(
                "warning: header claims %d records, scanned %d\n"
                % (self.count, seen))

    def files(self):
        out = []
        for name, size, attrs, data_off in self._records():
            out.append((name, size, attrs, data_off))
        out.sort()
        return out

    def read_file(self, data_off, size):
        self.f.seek(data_off)
        return self.f.read(size)


def open_image(path):
    with open(path, "rb") as f:
        magic = f.read(16)
    if magic == RpkgImage.MAGIC:
        return RpkgImage(path)
    return RomImage(path)


def main():
    ap = argparse.ArgumentParser(
        description="List or extract files from a Symbian ROM image "
                    "(core ROM / TRomHeader format) or RPKG container.")
    ap.add_argument("--list", metavar="IMAGE",
                    help="list the files contained in IMAGE")
    ap.add_argument("--extract", metavar="IMAGE",
                    help="extract files from IMAGE")
    ap.add_argument("--out", metavar="DIR", default="rom_out",
                    help="output directory for --extract (default: rom_out)")
    ap.add_argument("--prefix", metavar="PFX", default=None,
                    help="strip this drive prefix (e.g. 'z:') from paths "
                         "before mapping them under --out")
    ap.add_argument("--filter", metavar="SUBSTR", default=None,
                    help="only entries whose path contains SUBSTR "
                         "(case-insensitive)")
    ap.add_argument("--long", action="store_true",
                    help="show size and attributes in --list output")
    args = ap.parse_args()

    if not args.list and not args.extract:
        ap.error("one of --list or --extract is required")
    path = args.list or args.extract

    try:
        img = open_image(path)
    except (OSError, ValueError) as e:
        sys.stderr.write("error: %s\n" % e)
        return 1

    if isinstance(img, RomImage):
        print("Symbian core ROM: base=0x%08x size=0x%x restart=0x%08x built %s"
              % (img.rom_base, img.rom_size, img.restart_vector,
                 img.build_time))
    else:
        print("RPKG container: %d files declared, built %s"
              % (img.count, img.build_time))

    try:
        files = img.files()
    except ValueError as e:
        sys.stderr.write("error: %s\n" % e)
        return 1

    if args.filter:
        needle = args.filter.lower()
        files = [f for f in files if needle in f[0].lower()]

    if args.list:
        for path_, size, attrs, addr in files:
            if args.long:
                attrs_s = "".join(c for c, b in (
                    ("R", KEntryAttReadOnly), ("H", KEntryAttHidden),
                    ("S", KEntryAttSystem)) if attrs & b)
                print("%-60s %10d  %-3s 0x%08x" % (path_, size, attrs_s, addr))
            else:
                print(path_)
        print("-- %d file(s)" % len(files), file=sys.stderr)
        return 0

    # --extract
    prefix = args.prefix.lower() if args.prefix else None
    extracted = skipped = 0
    for path_, size, attrs, addr in files:
        rel = path_
        # strip a leading drive letter ("Z:\...") so both containers map
        # under the same output root
        if len(rel) > 2 and rel[1] == ':':
            rel = rel[2:]
        rel = rel.lstrip("\\/")
        if prefix and rel.lower().startswith(prefix):
            rel = rel[len(prefix):]
        rel = rel.lstrip("\\/")
        if not rel:
            skipped += 1
            continue
        out_path = os.path.join(args.out, rel.replace("\\", "/"))
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        try:
            if isinstance(img, RomImage):
                data = img.read_file(addr, size)
            else:
                data = img.read_file(addr, size)
        except ValueError as e:
            sys.stderr.write("skip %s: %s\n" % (path_, e))
            skipped += 1
            continue
        with open(out_path, "wb") as f:
            f.write(data)
        extracted += 1
        if extracted % 500 == 0:
            print("... %d files" % extracted, file=sys.stderr)
    print("extracted %d file(s) to %s (%d skipped)"
          % (extracted, args.out, skipped), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
