#!/usr/bin/env python3
"""r1_genuine_gui_boot_test.py -- one QEMU boot of the GENUINE GUI boot chain.

`variant/e32load.cpp:1658 kGenuineBootList` makes the kernel probe the boot
volume for eight FAT names and launch each one it finds through the same
FatReadPath + E32Run path the console shell uses:

    EFILE.E32  EFSRV.E32  ESTART.E32  E32STRT.E32
    FBSERV.E32  WSERV.E32  ESHELL.E32

(EFSRV/E32STRT are alternate names: the first file server wins the single
file-server slot, and E32STRT is the other spelling of estart.)  This test
stages EVERY launched component plus the resident provider DLLs their PE2
import sections name, boots the repo kernel exactly like
`tools/r1_qemu_smoke.py`, and asserts the loader's own log lines:

  * no guest exception / kernel panic / FAULT / KERN 4;
  * FBSERV.E32 and WSERV.E32 are really attempted and their bind result is
    reported (`GenuineBoot: <NAME> r=<r>`, plus the loader's
    `e32run: provider <key> unavailable r=<r>` when a provider DLL is absent);
  * EUSER ordinals bind (every `e32run: bind slot N ord O` in the log carries
    an ordinal inside the staged EUSER.DLL export directory);
  * ESHELL.E32 still launches and reaches its genuine prompt.

Nothing is claimed that the log does not print: a boot-list entry with no
`GenuineBoot:` line is reported as SILENTLY SKIPPED (FatReadPath did not find
that FAT name), never as a success.

Serial capture: /tmp/opencode/genuine_gui_boot.log.
Every QEMU run is serialised under flock(qemu-port/.sybian/qemu-slot.lock)
with LD_LIBRARY_PATH and R1_FS_CHANNEL removed from the environment.

Exit 0 = PASS (chain up, GUI servers bound, no faults).
Exit 2 = chain PASS, FBSERV/WSERV BLOCKED (reported with the exact log line).
Exit 1 = FAIL.

Only this file is created by this chunk; no other project file is touched.
"""
import argparse
import fcntl
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
KERNEL = PORT / "build" / "kernfull.elf"
EUSER = PORT / "EUSER.DLL"
GEN = PORT / "genuine" / "build"
FIXTURE = PORT / "build" / "user" / "GUISHELL.E32"
LOCK = PORT / ".sybian" / "qemu-slot.lock"

OUTDIR = Path("/tmp/opencode")
DISK = OUTDIR / "genuine_gui_boot.img"
FSIMG = OUTDIR / "genuine_gui_boot_fs.img"
LOG = OUTDIR / "genuine_gui_boot.log"

DISK_MB = 128
PART_START_LBA = 2048
# Genuine Symbian FAT32 requires >65525 clusters (BPB_TotSec16==0); an 8 MiB
# volume is classified FAT16 and rejected by CFatMountCB::MountL.  96 MiB gives
# ~193k clusters and is accepted.
PART_SECTORS = 196608
FS_SIZE = PART_SECTORS * 512
OFFSET_BYTES = PART_START_LBA * 512
QEMU_TIMEOUT = 60

# Boot-list components actually staged, in kGenuineBootList order.
# (label, source image, FAT name the kernel probes)
BOOT_STAGE = [
    ("EFILE", GEN / "EFILE.E32", "EFILE.E32"),
    ("ESTART", GEN / "estart_.E32", "ESTART.E32"),
    ("WSERV", GEN / "WSERV.E32", "WSERV.E32"),
    ("FBSERV", GEN / "FBSERV.E32", "FBSERV.E32"),
    # EWSRV.E32 (ECONS console server) is intentionally absent: it cannot
    # speak the WS32 protocol.  Genuine WSERV.E32 is the sole window server.
    ("ESHELL", GEN / "etshell_.E32", "ESHELL.E32"),
]

# kGenuineBootList names that are never staged, and why.
ALIASES = [
    ("EFSRV.E32", "EFILE.E32",
     "alternate file-server name; only one file server is launched and "
     "EFILE.E32 takes the slot"),
    ("E32STRT.E32", "ESTART.E32",
     "alternate estart name; staging it would launch estart twice"),
]

# Resident provider DLLs the staged images' PE2 import sections name.
DLL_STAGE = [
    ("EUSER", EUSER, "EUSER.DLL"),
    ("EFSRV", GEN / "EFSRV.DLL", "EFSRV.DLL"),
    ("GDI", GEN / "GDI.DLL", "GDI.DLL"),
    ("BITGDI", GEN / "BITGDI.DLL", "BITGDI.DLL"),
    ("FBSCLI", GEN / "FBSCLI.DLL", "FBSCLI.DLL"),
    ("SCDV", GEN / "SCDV.DLL", "SCDV.DLL"),
    ("WS32", GEN / "WS32.DLL", "WS32.DLL"),
    ("CONE", GEN / "CONE.DLL", "CONE.DLL"),
    ("EIKCORE", GEN / "EIKCORE.DLL", "EIKCORE.DLL"),
    ("EIKSRV", GEN / "EIKSRV.DLL", "EIKSRV.DLL"),
    ("EIKSRVC", GEN / "EIKSRVC.DLL", "EIKSRVC.DLL"),
    ("HAL", GEN / "HAL.DLL", "HAL.DLL"),
    ("SG", GEN / "SG.DLL", "SG.DLL"),
    ("WSGRAPHICDRAWER", GEN / "WSGRAPHICDRAWER.DLL", "WSGRAPHICDRAWER.DLL"),
    ("FNTSTR", GEN / "FNTSTR.DLL", "FNTSTR.DLL"),
    # FNTSTR imports estor.dll (its persistent font-store client); without it
    # FNTSTR's own ResidentLoad fails r=-1 and cascades to GDI/FBSERV.
    ("ESTOR", GEN / "ESTOR.DLL", "ESTOR.DLL"),
]

# Every remaining genuine image in s60stage/manifest.json (S60 apparc, ecom,
# text, uikon, avkon images), so ECOM plug-ins and S60 libraries can load at
# runtime.  Sources already staged above or by BOOT_STAGE are skipped by
# resolved path, so nothing is copied twice under two FAT names.
S60_MANIFEST = PORT / "s60stage" / "manifest.json"
RESOURCE_MANIFEST = PORT / "resources" / "manifest.json"
GRAPHICS_MANIFEST = PORT / "graphics" / "manifest.json"


def _manifest_stage():
    try:
        man = json.loads(S60_MANIFEST.read_text())
    except (OSError, ValueError):
        return []
    build = PORT / man.get("build_dir", "genuine/build")
    staged = {str(Path(p).resolve()) for _, p, _ in BOOT_STAGE + DLL_STAGE}
    out = []
    for img in man["images"]:
        src = build / img["file"]
        # Images kept beside their own builder (e.g. BCTESTPANE) carry a
        # port-relative path; resolve that before giving up.
        if not src.exists():
            alt = PORT / img["file"]
            if alt.exists():
                src = alt
        if not src.exists() or str(src.resolve()) in staged:
            continue
        staged.add(str(src.resolve()))
        out.append((img["name"], src, img.get("fat_name", img["file"])))
    return out


DLL_STAGE += _manifest_stage()

# Manifest-listed passive data, staged alongside the images but never part of
# the boot list or the loader: resources/manifest.json (.rsc/.rsg resource
# files -> \resource on the FAT volume) and graphics/manifest.json (genuine
# S60 .png artwork -> \graphics).
def _resource_stage():
    out = []
    try:
        man = json.loads(RESOURCE_MANIFEST.read_text())
    except (OSError, ValueError):
        man = {}
    for key, ent in man.items():
        fat = ent.get("fat_name") if isinstance(ent, dict) else None
        if fat:
            # Root-level passive data (e.g. genuine C:\WSINI.INI).
            src = PORT / "resources" / ent.get("file", fat)
            if src.exists():
                out.append((key.upper(), src, fat))
            continue
        for kind in ("rsc", "rsg"):
            name = ent.get(kind) if isinstance(ent, dict) else None
            src = PORT / "resources" / name if name else None
            if src is not None and src.exists():
                # ECOM registration resources must live under \resource\plugins\
                # (RegistryData.h:64); a manifest entry can override the default
                # \resource\<name> destination with <kind>_fat.
                fat = ent.get(kind + "_fat", "resource/" + name)
                out.append((key.upper(), src, fat))
    try:
        gman = json.loads(GRAPHICS_MANIFEST.read_text())
    except (OSError, ValueError):
        gman = {}
    for ent in gman.get("assets", []):
        out_rel = ent.get("output", "") if isinstance(ent, dict) else ""
        if not out_rel.lower().endswith(".png"):
            continue
        src = PORT / "graphics" / out_rel
        if src.exists():
            out.append((Path(out_rel).stem.upper(), src,
                        "graphics/" + Path(out_rel).name))
    return out


RESOURCE_STAGE = _resource_stage()

# Genuine application resource at the path CEikApplication::ResourceFileName()
# builds (\Resource\Apps\<exe>.rsc).  Appended after _resource_stage() so the
# manifest test still derives that function only from resources/ + graphics/.
RESOURCE_STAGE += [
    ("BCTESTPANE_APP_RSC",
     PORT / "genuine" / "bctestpane" / "obj" / "bctestpane.rsc",
     "resource/apps/bctestpane.rsc"),
    # Genuine UIKLAF compiled resources (uiklaf migration outputs), staged at
    # \resource\uiklaf\ where the EIKCORE/EIKCTL resource readers find them.
    ("UIKLAF_EIKCORE_RSC",
     PORT / "genuine" / "uiklaf" / "obj" / "eikcore.rsc",
     "resource/uiklaf/eikcore.rsc"),
    ("UIKLAF_EIKPRIV_RSC",
     PORT / "genuine" / "uiklaf" / "obj" / "eikpriv.rsc",
     "resource/uiklaf/eikpriv.rsc"),
    # AppArc registration resource at the non-ROM import path: genuine
    # aplappregfinder.cpp scans private\10003a3f\apps\ only on ROM drives and
    # private\10003a3f\import\apps\ on non-ROM drives (aplappregfinder.cpp:263,
    # 288-291); C: here is FAT non-ROM, so without this copy
    # CEikApplication::PreDocConstructL leaves KErrNotFound (EIKAPP.CPP:143).
    ("BCTESTPANE_REG_IMPORT (AppArc registration resource, non-ROM import path)",
     PORT / "genuine" / "bctestpane" / "obj" / "bctestpane_reg.rsc",
     "private/10003a3f/import/apps/bctestpane_reg.rsc"),
    # The genuine resolver locates the application binary under \sys\bin\
    # (aplappinforeader.cpp:35, 835); a copy of the same image staged there
    # under its executable name.  The root BCTESTPANE.E32 staging (via
    # s60stage/manifest.json) stays untouched.
    ("BCTESTPANE_SYSBIN (AppArc resolver binary, sys/bin copy)",
     PORT / "genuine" / "bctestpane" / "BCTESTPANE.E32",
     "sys/bin/bctestpane.exe"),
    # ECOM reads plug-in DLL info from \sys\bin\ (SaveSecurityInfoL), while
    # the CDL watcher derives the root C:<uid>.dll name.  Stage both.
    ("10281F13_SYSBIN (ECOM security-check copy, sys/bin)",
     PORT / "genuine" / "build" / "10281F13.DLL",
     "sys/bin/10281F13.DLL"),
    ("10281F13_CDL_DETAIL (watcher detail resource)",
     PORT / "resources" / "10281f13_cdl_detail.rsc",
     "resource/cdl/10281F13_cdl_detail.rsc"),
    ("101FE2AA_REG (ECOM registration resource)",
     PORT / "resources" / "101fe2aa.rsc",
     "resource/plugins/101fe2aa.rsc"),
    ("101FE2AA_CDL_DETAIL (watcher detail resource)",
     PORT / "resources" / "101fe2aa_cdl_detail.rsc",
     "resource/cdl/101FE2AA_cdl_detail.rsc"),
]

# The EUSER-importing fixture, staged and typed at the prompt exactly like
# tools/r1_qemu_smoke.py does (8.3 name "guishell", no extension).
FIXTURE_STAGE = [("GUISHELL", FIXTURE, "guishell")]

# Diagnostics: --only/--skip narrow the staged set so a fault can be pinned to
# one component without editing anything outside this file.
STAGED_BOOT = list(BOOT_STAGE)
STAGED_FIXTURE = list(FIXTURE_STAGE)
STAGED_DLL = list(DLL_STAGE)
STAGED_RESOURCE = list(RESOURCE_STAGE)


def select(only, skip):
    """Narrow the staged set from --only/--skip; renames nothing on the disk.

    --only names components (EFILE, WSERV, GUISHELL, ...): a component name
    narrows the boot list, a DLL label (GDI, ...) narrows the provider DLLs,
    a resource label (EIKCTL, QGN_MENU_FOLDER_APPS, ...) narrows the passive
    data files.  --skip always removes an entry, and applies to all sets.
    """
    global STAGED_BOOT, STAGED_FIXTURE, STAGED_DLL, STAGED_RESOURCE
    only, skip = set(only or ()), set(skip or ())
    boot_labels = {e[0] for e in BOOT_STAGE + FIXTURE_STAGE}
    dll_labels = {e[0] for e in DLL_STAGE}
    resource_labels = {e[0] for e in RESOURCE_STAGE}

    def keep(entries, sel):
        return [e for e in entries if (not sel or e[0] in sel) and e[0] not in skip]
    STAGED_BOOT = keep(BOOT_STAGE, only & boot_labels)
    STAGED_FIXTURE = keep(FIXTURE_STAGE, only & boot_labels)
    STAGED_DLL = keep(DLL_STAGE, only & dll_labels)
    STAGED_RESOURCE = keep(RESOURCE_STAGE, only & resource_labels)


def set_paths(log=None, tag=""):
    global DISK, FSIMG, LOG
    if tag:
        DISK = OUTDIR / f"genuine_gui_boot_{tag}.img"
        FSIMG = OUTDIR / f"genuine_gui_boot_{tag}_fs.img"
    if log:
        LOG = Path(log)

# These providers are now built by genuine/providers/{sg,hal,wsgd}/ and staged
# in DLL_STAGE above.  Keep the names so a "provider <key> unavailable" line in
# a future boot log is reported as a concrete staging/binding failure.
UNBUILT_PROVIDERS = {
    "sg": "SG.DLL (screen-gateway provider, imported by FBSERV/FBSCLI)",
    "hal": "HAL.DLL (hal.dll providers, imported by WSERV)",
    "wsgraphicdrawer": "WSGRAPHICDRAWER.DLL (imported by WSERV)",
}

FAULT_KEYS = ("Exc ", "PanicKernExec", "FAULT:", "KERN 4", "KERN-4",
              "HEAP CORRUPTED", "Panic ")  # Panic 4 == K::ESystemThreadPanic

# Kernel debug-port diagnostics for a faulting thread, e.g.
#   PD: #PF pid=17 cr2=0x01010189 err=0x05 eip=0x002371bd user=1 inUserRange=0
#   PD: #PF thread=<!Fontbitmapserver>
# These carry no "Exc " key, so FAULT_KEYS alone misses them; they are still a
# guest user thread taking a kernel-reported fault (page fault / general
# protection / invalid opcode).
KERNEL_FAULT_RE = re.compile(r"\bPD: #(?:PF|GP|UD)\b")

rows = []          # (state, name, detail) with state True / False / None


def row(name, ok, detail=""):
    rows.append((bool(ok), name, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""))
    return ok


def blocked(name, detail):
    rows.append((None, name, detail))
    print(f"  [BLOCKED] {name}: {detail}")


def sh(*args, **kw):
    print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    return subprocess.run([str(a) for a in args], **kw)


def clean_env():
    """The two guest-visible build switches must not leak into a run."""
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "R1_FS_CHANNEL"):
        env.pop(k, None)
    return env


# --- E32 image helpers (header only; nothing is executed here) --------------
def image_header(path):
    blob = Path(path).read_bytes()
    code_size, data_size = struct.unpack_from("<2i", blob, 48)
    dll_refs, = struct.unpack_from("<i", blob, 84)
    exp_count, = struct.unpack_from("<i", blob, 92)
    text_size, = struct.unpack_from("<i", blob, 96)
    imp_off, = struct.unpack_from("<I", blob, 108)
    blocks = []
    if imp_off and dll_refs:
        for i in range(dll_refs):
            name_off, count = struct.unpack_from("<Ii", blob, imp_off + 4 + 8 * i)
            start = imp_off + name_off
            end = blob.index(b"\0", start)
            key = blob[start:end].decode("ascii", "replace").split(".")[0].split("{")[0]
            blocks.append((key, count))
    return {"size": len(blob), "imports": sum(c for _, c in blocks),
            "blocks": blocks, "exports": exp_count,
            "iat_bytes": code_size - text_size}


def euser_exports():
    return image_header(EUSER)["exports"]


def providers_without_image(src):
    """[(key, slots)] of an image's import blocks whose DLL image does not
    exist on this tree, so the loader cannot stage it either.  Header-derived
    fact, reported as a forecast -- not an observation."""
    have = {p.name.upper() for p in GEN.glob("*.DLL")}
    have.add(EUSER.name.upper())
    return [(k, c) for k, c in image_header(src)["blocks"]
            if f"{k.upper()}.DLL" not in have]


# --- disk staging (same geometry as tools/r1_qemu_smoke.py) -----------------
def stage():
    staged = []
    for label, src, name in (STAGED_BOOT + STAGED_FIXTURE + STAGED_DLL
                             + STAGED_RESOURCE):
        if not Path(src).exists():
            row(f"{label} source image present", False, f"missing {src}")
            continue
        staged.append((label, Path(src), name))
    if not row("kernel image present", KERNEL.exists(), str(KERNEL)):
        return None

    print(f"== building {DISK} ({DISK_MB} MB) with a {FS_SIZE >> 10} KiB FAT32 volume")
    for p in (DISK, FSIMG):
        if p.exists():
            p.unlink()
    with open(DISK, "wb") as f:
        f.truncate(DISK_MB * 1024 * 1024)
    with open(FSIMG, "wb") as f:
        f.truncate(FS_SIZE)
    sh("mkfs.fat", "-F", "32", FSIMG, check=True)
    made_dirs = set()
    for label, src, name in staged:
        parts = name.split("/")
        for i in range(1, len(parts)):
            d = "/".join(parts[:i])
            if d not in made_dirs:
                sh("mmd", "-i", FSIMG, f"::/{d}", check=True)
                made_dirs.add(d)
        sh("mcopy", "-i", FSIMG, src, f"::{name}", check=True)

    data = FSIMG.read_bytes()
    if len(data) > FS_SIZE:
        raise SystemExit("FAT image larger than partition")
    with open(DISK, "r+b") as f:
        f.seek(OFFSET_BYTES)
        f.write(data)
        entry = (bytes([0x80, 0x00, 0x02, 0x00, 0x0C, 0x00, 0x02, 0x00])
                 + PART_START_LBA.to_bytes(4, "little")
                 + PART_SECTORS.to_bytes(4, "little"))
        mbr = bytearray(512)
        mbr[446:462] = entry
        mbr[510], mbr[511] = 0x55, 0xAA
        f.seek(0)
        f.write(mbr)

    listing = sh("mdir", "-i", f"{DISK}@@{OFFSET_BYTES}", "-/", "::", check=True,
                 capture_output=True, text=True).stdout
    norm = "".join(listing.lower().split()).replace(".", "")
    missing = [name for _, _, name in staged
               if name.rsplit("/", 1)[-1].lower().replace(".", "") not in norm]
    row("every staged image is listed on the FAT volume",
        not missing, ", ".join(name for _, _, name in staged)
        if not missing else f"missing {missing}")
    return staged


# --- the boot (identical QEMU command line to tools/r1_qemu_smoke.py) -------
def run_qemu():
    qemu = [
        "timeout", str(QEMU_TIMEOUT), "qemu-system-i386",
        "-M", "q35", "-m", "128",
        "-netdev", "user,id=n0",
        "-device", "e1000,netdev=n0",
        "-audiodev", "none,id=a0",
        "-device", "AC97,audiodev=a0",
        "-vga", "std",
        "-display", "none", "-serial", "stdio",
        "-kernel", str(KERNEL),
        "-drive", f"file={DISK},format=raw,snapshot=on,if=none,id=d0",
        "-device", "ich9-ahci,id=sata",
        "-device", "ide-hd,drive=d0,bus=sata.0",
        "-monitor", "none", "-no-reboot",
    ]
    if LOG.exists():
        LOG.unlink()
    # Leading newline then the fixture name, at the timings the smoke test
    # uses; the runtime chain itself launches during Init3, before the prompt.
    feeder = ("sleep 1.5; printf '\\n'; "
              "sleep 3.0; printf 'guishell\\n'; "
              "sleep 6.0")
    cmd = (f"{{ {feeder}; }} | "
           + " ".join(shlex.quote(a) for a in qemu)
           + f" > {shlex.quote(str(LOG))} 2>&1")
    print(f"== booting {KERNEL} (timeout {QEMU_TIMEOUT}s) under "
          f"flock({LOCK.relative_to(REPO)})", flush=True)
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)   # serialise every QEMU run
        try:
            r = subprocess.run(["bash", "-c", cmd], env=clean_env(), check=False)
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    print(f"qemu wrapper exit {r.returncode} (124 == timeout killed it, expected)")
    return LOG.read_text(errors="replace") if LOG.exists() else ""


# --- log analysis -----------------------------------------------------------
def entry_segments(text):
    """{BOOT NAME: log text between the previous launch and this GenuineBoot
    line} -- the loader's own attempt sequence (variant/e32load.cpp:1689-1696).

    Also returns the boot-list order seen and the tail after the last launch,
    which is what an attempt aborted by a fault looks like.
    """
    marks = [(m.group(1), m.start()) for m in
             re.finditer(r"GenuineBoot: ([A-Z0-9_.]+\.E32) r=", text)]
    segs = {}
    prev = 0
    for name, pos in marks:
        segs.setdefault(name, text[prev:pos])
        prev = pos
    return segs, [name for name, _ in marks], text[prev:]


def fault_lines(seg):
    """Fault/panic lines inside one segment, in log order."""
    return [ln.strip() for ln in seg.splitlines()
            if any(k in ln for k in FAULT_KEYS)]


def kernel_fault_lines(text):
    """Kernel-reported user faults as (lineno, line, regime), in log order.

    lineno is 1-based within ``text`` (the serial log), so a hit can be quoted
    as LOG:lineno.
    """
    out = []
    for n, ln in enumerate(text.splitlines(), 1):
        m = KERNEL_FAULT_RE.search(ln)
        if m:
            out.append((n, ln.strip(), m.group(0)))
    return out


def launched(text, name):
    return re.search(rf"GenuineBoot: {re.escape(name)} r=0\b", text) is not None


def launch_result(text, name):
    m = re.search(rf"GenuineBoot: {re.escape(name)} r=(-?\d+) pid=(\d+)", text)
    return (int(m.group(1)), int(m.group(2))) if m else None


def segment_problem(seg):
    """First loader complaint inside one entry's attempt segment."""
    for pat in (r"e32run: provider (\S+) unavailable r=(-?\d+)",
                r"e32run: ordinal (-?\d+) out of range \(have (-?\d+)\)",
                r"e32run: slot (-?\d+) provider not resident",
                r"e32run: validate r=-(?!0)\d+",
                r"E32LoadDll: FatReadPath r=-(?!0)\d+",
                r"E32LoadDll: E32Validate r=-(?!0)\d+"):
        m = re.search(pat, seg)
        if m:
            return m.group(0)
    return None


def report_chain(text):
    segments, order, tail = entry_segments(text)
    print("-- boot list (kGenuineBootList order: EFILE, EFSRV, ESTART, E32STRT, "
          "WSERV, FBSERV, ESHELL)")
    print(f"   launches seen, in log order: {' '.join(order) if order else '(none)'}")

    # An entry with no GenuineBoot line either had no FAT name (silently
    # skipped) or had its attempt killed by a kernel fault (the loader's own
    # lines for it are in the log).  Never credit either as a launch.
    stopped_at = None
    for _, _, name in STAGED_BOOT:
        if launch_result(text, name) is not None:
            continue
        if stopped_at is not None:
            row(f"{name} attempted by the loader", False,
                f"not reached -- the boot stopped during {stopped_at}")
            continue
        seg = segments.get(name) or tail
        fault = fault_lines(seg)
        if fault or "e32run: validate r=0" in seg or "E32LoadDll" in seg:
            stopped_at = name
            row(f"{name} attempted by the loader", False,
                "attempt ABORTED after the loader read/validated the image: "
                + " | ".join(fault) if fault else
                "attempt ABORTED before the launch line; see the log tail")
            if fault:
                print("        fault during the attempt:")
                for ln in fault[:4]:
                    print("         ", ln[:200])
        else:
            row(f"{name} attempted by the loader", False,
                f"SILENTLY SKIPPED -- no 'GenuineBoot: {name}' line, no loader "
                f"line and no error, so FatReadPath did not find \\{name} on the "
                "boot volume")
    for name, primary, why in ALIASES:
        print(f"  [n/a ] {name}: not staged -- {why} (primary {primary})")

    for label, src, name in STAGED_BOOT:
        got = launch_result(text, name)
        if got is None:
            continue
        r, pid = got
        seg = segments.get(name, "")
        if r == 0:
            row(f"{name} launched (r=0, pid={pid})", True,
                f"{image_header(src)['imports']} import slots")
        else:
            row(f"{name} launched (r=0)", False,
                f"GenuineBoot: {name} r={r} pid={pid}: "
                + (segment_problem(seg) or "no loader complaint in the segment"))

    # EUSER: resident once, and every bound ordinal inside its export table.
    exps = euser_exports()
    m = re.search(r"e32run: EUSER\.DLL resident .*exports=(\d+)", text)
    row("EUSER.DLL is resident with its genuine export count",
        m is not None and int(m.group(1)) == exps,
        f"{m.group(1) if m else 'no resident line'} vs {exps} in the header")
    row("EUSER.DLL is loaded exactly once (idempotent resident load)",
        text.count("e32run: EUSER.DLL resident") == 1,
        f"{text.count('e32run: EUSER.DLL resident')} resident lines")

    ords = [(int(a), int(b)) for a, b in
            re.findall(r"e32run: bind slot (-?\d+) ord (\d+) ->", text)]
    bad = [o for o in ords if not 1 <= o[1] <= exps]
    chain_slots = sum(image_header(src)["imports"] for _, src, name in STAGED_BOOT
                      if launched(text, name))
    row("every EUSER ordinal bound comes from the staged EUSER.DLL",
        ords and not bad,
        f"{len(ords)} bind lines, ordinals in [1,{exps}]"
        + (f", out of range {bad[:4]}" if bad else ""))
    row("the chain bound at least its own import slots",
        len(ords) >= chain_slots,
        f"{len(ords)} bind lines >= {chain_slots} slots of the launched components")
    unbound = re.findall(r"e32run: (?:slot -?\d+ provider not resident|"
                         r"ordinal -?\d+ out of range \(have -?\d+\))", text)
    row("no bound process was left with an unbound import slot",
        not unbound, f"{len(unbound)} slot(s)" if unbound else "no complaints")

    # ESHELL still the shell.
    reached_shell = launched(text, "ESHELL.E32")
    row("genuine ESHELL banner", "ESHELL 0.01(4011)" in text,
        "etshell ts_main.cpp CShell::DoBanner" if reached_shell else
        "ESHELL never launched -- the boot stopped before it")
    row("genuine ESHELL prompt", bool(re.search(r"C:[/\\]>", text)),
        r"C:\> / C:/> CLineEdit prompt" if reached_shell else
        "no prompt: ESHELL never launched")

    # The staged EUSER-importing fixture, typed at the prompt the way
    # tools/r1_qemu_smoke.py types it.  Informational: on this boot chain the
    # fixture's UID3 collides with EFILE.E32's, so the loader's single-owner
    # guard refuses it -- that is not a GUI-boot failure.
    if STAGED_FIXTURE:
        if "single-owner: guishell" in text:
            print("  [info] \\guishell launch refused by the single-owner guard "
                  "(uid3 0x100000bf is the running EFILE.E32) -- expected once "
                  "the genuine file server owns that UID")
        elif "guishell started" in text:
            print("  [info] \\guishell ran from the genuine prompt")
        else:
            print("  [info] \\guishell: no run marker (typed 4.5 s into the boot)")

    # Resident provider DLLs the images import.
    for label, src, name in STAGED_DLL:
        if not launched(text, name.replace(".DLL", ".E32")):
            continue
        seg = segments.get(name.replace(".DLL", ".E32"), "")
        if re.search(rf"e32run: {re.escape(name)} resident .*exports=(\d+)", seg):
            m2 = re.search(rf"e32run: {re.escape(name)} resident .*exports=(\d+)", seg)
            row(f"{name} resident and bound for {name.replace('.DLL', '.E32')}",
                int(m2.group(1)) == image_header(src)["exports"],
                f"exports={m2.group(1)} (header {image_header(src)['exports']})")
        elif "E32LoadDll: FatReadPath" in seg and name not in seg:
            row(f"{name} was reached by the loader", False,
                f"{name.replace('.DLL', '.E32')} failed before importing {name}; "
                "see the e32run: provider line above")

    # FBSERV / WSERV: the GUI servers this gate is about.  ECONS EWSRV is not
    # in the genuine boot list; WSERV is the WS32-speaking window server.
    print("-- GUI servers")
    for name in ("FBSERV.E32", "WSERV.E32"):
        got = launch_result(text, name)
        src = dict((n, s) for _, s, n in STAGED_BOOT).get(name)
        if src is None:
            continue
        h = image_header(src)
        shape = (f"{h['imports']} import slots from "
                 + ", ".join(f"{k}x{c}" for k, c in h["blocks"]))
        if got is None:
            continue
        r, pid = got
        if r == 0:
            row(f"{name} loaded and bound ({shape})", True, f"pid={pid}")
            continue
        seg = segments.get(name, "")
        problem = segment_problem(seg)
        prov = re.search(r"e32run: provider (\S+) unavailable", seg)
        detail = f"{shape}; loader: {problem or 'no complaint in segment'}"
        if prov and prov.group(1) in UNBUILT_PROVIDERS:
            detail += f"; no image exists for provider '{prov.group(1)}': " \
                      f"{UNBUILT_PROVIDERS[prov.group(1)]}"
        absent = providers_without_image(src)
        if absent:
            detail += "; blocks with no DLL image on this tree (header-derived, " \
                      "they bind after the block the loader stopped on): " + \
                      ", ".join(f"{k}x{c}" for k, c in absent)
        blocked(f"{name} binds its import sections", detail)


def report_faults(text):
    fault_lines = [ln for ln in text.splitlines() if any(k in ln for k in FAULT_KEYS)]
    row("no guest exception / panic / FAULT / KERN 4", not fault_lines,
        f"{len(fault_lines)} suspect line(s)" if fault_lines else "clean")
    if fault_lines:
        print("\n== fault excerpt")
        for ln in fault_lines[:12]:
            print("   ", ln[:220])
    kern = kernel_fault_lines(text)
    row("no kernel-reported user faults (PD: #PF/#GP/#UD)", not kern,
        (f"{len(kern)} kernel-reported user fault line(s), first at "
         f"{LOG}:{kern[0][0]} ({kern[0][2]})") if kern else "clean")
    if kern:
        print("\n== kernel-reported user fault excerpt"
              " (a guest thread faulted; kernel debug-port diagnostics)")
        for n, ln, regime in kern[:12]:
            print(f"    {LOG}:{n}: {ln[:200]}")
        if len(kern) > 12:
            print(f"    ... {len(kern) - 12} more (see the serial log)")
    return fault_lines


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep-disk", action="store_true",
                    help="reuse the staged disk image if it already exists")
    ap.add_argument("--no-run", action="store_true",
                    help="stage only; do not boot QEMU")
    ap.add_argument("--only", action="append", metavar="LABEL",
                    help="stage only these components (EFILE, ESTART, WSERV, "
                         "FBSERV, ESHELL, GUISHELL, or a DLL label such "
                         "as GDI); repeatable")
    ap.add_argument("--skip", action="append", metavar="LABEL",
                    help="never stage this component; repeatable")
    ap.add_argument("--log", help=f"serial log path (default: {LOG})")
    ap.add_argument("--tag", default="",
                    help="suffix for the disk image names (diagnostics)")
    args = ap.parse_args()
    select(args.only, args.skip)
    set_paths(args.log, args.tag)

    for tool in ("qemu-system-i386", "mkfs.fat", "mcopy", "mdir", "timeout"):
        if not shutil.which(tool):
            sys.exit(f"required tool missing: {tool}")

    print("== r1_genuine_gui_boot_test: genuine GUI boot chain in QEMU")
    print(f"kernel: {KERNEL}")
    print(f"log   : {LOG}")
    if not (args.keep_disk and DISK.exists()):
        if stage() is None:
            print("\nRESULT: FAIL (inputs missing)")
            return 1
    if args.no_run:
        return 0

    text = run_qemu()
    if not text.strip():
        print("\nRESULT: FAIL (empty serial log)")
        return 1
    LOG.parent.mkdir(parents=True, exist_ok=True)

    print("\n== kernel/loader anchors")
    for needle, label in (
            ("KERN spawning genuine boot DThread", "boot DThread spawned"),
            ("GenuineBoot: probing boot volume", "boot list probing the volume"),
            ("PortTrap: exec 128 (SessionCreate) trace wrapper installed",
             "session-create trace in place"),
            ("GenuineBoot: file server up, svcmgr fallback skipped",
             "boot list ran to completion (file server up, no svcmgr fallback)")):
        row(label, needle in text, "")

    report_chain(text)
    print("\n== faults")
    faults = report_faults(text)

    failed = [r for r in rows if r[0] is False]
    blocks = [r for r in rows if r[0] is None]
    passed = [r for r in rows if r[0] is True]
    print(f"\n{len(passed)} PASS, {len(failed)} FAIL, {len(blocks)} BLOCKED")
    for _, name, detail in blocks:
        print(f"  BLOCKED {name}")
        print(f"          {detail}")
    print(f"serial log: {LOG}")
    if failed:
        print("\n== evidence (relevant log lines, bind lines elided)")
        keys = ("genuineboot", "provider", "unavailable", "e32loaddll", "fault",
                "exc ", "panic", "resident", "validate r=")
        shown = 0
        for ln in text.splitlines():
            low = ln.lower()
            if "bind slot" in low or not any(k in low for k in keys):
                continue
            print("   ", ln[:220])
            shown += 1
            if shown >= 80:
                print("    ... (see the serial log)")
                break
        print("\nRESULT: FAIL")
        return 1
    if blocks:
        print("\nRESULT: BLOCKED (chain boots; GUI servers cannot bind)")
        return 2
    print("\nRESULT: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
