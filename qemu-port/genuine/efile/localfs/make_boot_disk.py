#!/usr/bin/env python3
"""make_boot_disk.py -- restage a GUI-boot disk on a FAT32 volume genuine
Symbian F32 will actually mount.

Why this exists
---------------
The FSY the port runs is the genuine FAT32 file system (fileserver/sfat32,
built by genuine/efile/localfs/build_local_fsy.py).  Its mount path classifies
the volume from the BPB:

    TFatBootSector::FatType()   sfat32/sl_bpb32.cpp:255
        clusterCnt = dataSec / SectorsPerCluster;  <4085 FAT12, <65525 FAT16,
        else FAT32
    TFatBootSector::IsValid()   sfat32/sl_bpb32.cpp:45
        FAT32 requires TotalSectors()==0 (BPB_TotSec16 must be 0) ...

`mkfs.fat -F 32` on a small volume writes the sector count into the 16-bit
field and leaves only ~16k clusters, which genuine Symbian code classifies as
FAT16 and then rejects (FatSz16 == 0).  That is a property of the *volume*, not
of the port: a real phone's FAT32 volume has >65525 clusters and BPB_TotSec16
== 0.  tools/r1_genuine_gui_boot_test.py stages an 8 MiB volume, which is below
both thresholds, so C: cannot be mounted on it by any genuine code.

This helper takes the disk that harness just staged, copies its file set onto a
spec-compliant FAT32 partition (default 96 MiB, i.e. ~196k clusters) at the same
MBR offset (LBA 2048), and writes a matching MBR - the same layout the harness
uses, only with a volume genuine F32 accepts.  Boot it with

    python3 tools/r1_genuine_gui_boot_test.py --keep-disk --tag mount

after writing the image to OUTDIR/genuine_gui_boot_mount.img.

Usage:
  python3 genuine/efile/localfs/make_boot_disk.py --src DISK --dst DISK \
      [--part-mb 96] [--work DIR]
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

SECTOR = 512
PART_START_LBA = 2048           # same offset as tools/r1_genuine_gui_boot_test.py
OFFSET = PART_START_LBA * SECTOR


def run(*args):
    print("+", " ".join(str(a) for a in args), flush=True)
    subprocess.run([str(a) for a in args], check=True)


def out(*args):
    return subprocess.run([str(a) for a in args], check=True,
                          capture_output=True, text=True).stdout


def copy_tree(root, img):
    """Copy one extracted tree into an image root, creating directories first
    (same shape as tools/r1_genuine_gui_boot_test.py stage())."""
    made = set()
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        parts = rel.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d not in made:
                run("mmd", "-i", img, f"::{d}")
                made.add(d)
        if p.is_file():
            run("mcopy", "-i", img, str(p), f"::{rel}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True, help="disk staged by the boot test")
    ap.add_argument("--dst", required=True, help="disk to write")
    ap.add_argument("--part-mb", type=int, default=96,
                    help="FAT32 partition size in MiB (default 96: ~196k "
                         "clusters, above genuine FAT32's 65525-cluster floor)")
    ap.add_argument("--work", default=None, help="scratch directory")
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    if not src.is_file():
        sys.exit(f"missing staged disk {src}")
    sos = f"{src}@@{OFFSET}"
    with open(src, "rb") as f:
        f.seek(OFFSET)
        boot = f.read(SECTOR)
    if b"FAT32" not in boot[82:90]:
        sys.exit(f"{src} partition is not a FAT32 volume "
                 f"(boot sector label {boot[82:90]!r})")

    work = Path(args.work) if args.work else dst.parent / (dst.stem + "_work")
    if work.exists():
        shutil.rmtree(work)
    files = work / "files"
    files.mkdir(parents=True)

    # 1. take the file set off the harness volume
    run("mcopy", "-s", "-i", sos, "::*", str(files) + "/")

    # 2. format a spec-compliant FAT32 partition of the requested size
    part = work / "part.img"
    with open(part, "wb") as f:
        f.truncate(args.part_mb * 1024 * 1024)
    run("mkfs.fat", "-F", "32", str(part))
    copy_tree(files, str(part))

    # 3. lay it out at the harness's partition offset with a matching MBR
    sectors = args.part_mb * 1024 * 1024 // SECTOR
    with open(dst, "wb") as f:
        f.truncate(OFFSET + args.part_mb * 1024 * 1024)
        f.seek(OFFSET)
        f.write(part.read_bytes())
        entry = (bytes([0x80, 0x00, 0x02, 0x00, 0x0C, 0x00, 0x02, 0x00])
                 + PART_START_LBA.to_bytes(4, "little")
                 + sectors.to_bytes(4, "little"))
        mbr = bytearray(512)
        mbr[446:462] = entry
        mbr[510], mbr[511] = 0x55, 0xAA
        f.seek(0)
        f.write(mbr)

    listing = out("mdir", "-i", f"{dst}@@{OFFSET}", "-/", "::")
    print(listing)
    print(f"wrote {dst} ({dst.stat().st_size} bytes, FAT32 {args.part_mb} MiB "
          f"partition at LBA {PART_START_LBA})")


if __name__ == "__main__":
    main()
