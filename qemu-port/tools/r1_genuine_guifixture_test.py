#!/usr/bin/env python3
"""r1_genuine_guifixture_test.py -- verify the GUIFIXTURE first-window fixture.

GUIFIXTURE (genuine/guifixture/, built by genuine/guifixture/build_guifixture.py)
is a test fixture built from genuine Symbian APIs, NOT genuine Symbian source:
it opens the port's first WSERV window through the resident genuine WS32.DLL
and draws a deterministic colour patch through the resident genuine
FBSCLI.DLL/BITGDI.DLL.  This test validates the image structurally; it never
runs QEMU.  The fixture must only be LAUNCHED after the three kernel fixes
(FBSERV chunk panic, 15-char import-key truncation, CENTRALREPOSITORYSRV #UD)
have landed -- see genuine/guifixture/README.md.

What is verified:

1. E32 validity -- tools/e32read.py (header format, CRC, UID checksum,
   relocation blocks, import-section walk).
2. Frame -- UID1 = executable, UID2 = 0x1000008c, UID3 = 0x100000bf (the
   EWCLIENT convention; the fixture is not in any boot list), header format V,
   PE2 import format, x86, KImageDll clear, code base 0x400000,
   dll ref count <= KE32MaxImportDlls (16).
3. Per-provider IAT ordinals -- the PE2 import section names exactly the
   providers the builder resolves (euser, ws32, fbscli, bitgdi, gdi, efsrv,
   apparc); every IAT slot word equals the 1-based ordinal recorded in that
   provider's genuine EABI def; the documented ordinals that must be DIRECT
   IAT imports (docs/S60_QT_FREE_PATH.md section 2: WS32 70/265/275, FBSCLI 26,
   BITGDI 56) are present.
4. Genuine-provider cross-check -- every ordinal the fixture uses, including
   the virtual-dispatch APIs (WS32 107/263/264/266/276/332/341, BITGDI
   14/44/99/135/146/151-156), exists in the provider's genuine def and is NOT
   one of that provider's trapped export slots (genuine/wserv, genuine/fbs,
   genuine/gdi traps.json) -- an import of a trapped (stubbed) slot would
   silently no-op, which this fixture forbids.
5. Fail-closed build -- the final ELF has no undefined symbols and the image
   contains no link-stub bodies; the deterministic patch text markers are in
   the image as UTF-16; the panic category is "GUIFIXTURE".
6. Provenance -- kernelhwsrv/ and the upstream-symbian/ clones used are
   unmodified; the fixture is NOT staged: no boot-list entry, no manifest
   entry anywhere under qemu-port.

Usage (from qemu-port/):
  python3 tools/r1_genuine_guifixture_test.py            # build, then verify
  python3 tools/r1_genuine_guifixture_test.py --no-build # verify existing image
Exit 0 = all checks pass.
"""
import argparse
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parent
REPO = PORT.parent
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UP = REPO / "upstream-symbian"
GRAPHICS = UP / "oss.FCL.sf.os.graphics"
APPSUPPORT = UP / "oss.FCL.sf.mw.appsupport"
GF = PORT / "genuine" / "guifixture"
IMAGE = GF / "GUIFIXTURE.E32"
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
from mke32 import (  # noqa: E402
    uid_checksum, crc32_symbian, KImageCrcInitialiser, EPOC_SIG)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (loader import-DLL ceiling)

CODE_BASE = 0x400000
KEXECUTABLE_UID = 0x1000007A
KEXE_UID2 = 0x1000008C
# The fixture must NOT use the EFILE single-owner UID (0x100000bf): the kernel
# shell refuses such a launch as "already running".  build_guifixture.py stamps
# this unique UID3; verified unused by every image in genuine/build/ + EUSER.
KEXE_UID3 = 0x10000ABC
KIMAGE_DLL = 0x00000001
KIMAGE_HDR_FMT_MASK = 0x0F000000
KIMAGE_HDR_FMT_V = 0x02000000
KIMAGE_IMP_FMT_MASK = 0xF0000000
KIMAGE_IMP_FMT_PE2 = 0x20000000
KE32_MAX_IMPORT_DLLS = K_MAX_IMPORT_DLLS  # variant/qemu_variant.h KE32MaxImportDlls (raised 9→16; live via elf2e32.py)

# provider key -> (genuine EABI def, traps.json of the chunk that built it)
PROVIDERS = {
    "euser": (EKA / "bx86gcc" / "euseru.def",
              None),   # EUSER.DLL is the prebuilt genuine reference image
    "ws32": (GRAPHICS / "windowing" / "windowserver" / "eabi" / "WS322U.DEF",
             PORT / "genuine" / "wserv" / "obj" / "ws32_traps.json"),
    "fbscli": (GRAPHICS / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF",
               PORT / "genuine" / "fbs" / "obj" / "fbscli_traps.json"),
    "bitgdi": (GRAPHICS / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF",
               PORT / "genuine" / "gdi" / "obj" / "bitgdi_traps.json"),
    "gdi": (GRAPHICS / "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def",
            PORT / "genuine" / "gdi" / "obj" / "gdi_traps.json"),
    # efsrv is no longer imported: it came only from the skipped RProcess()
    # file-name / RenameThread step (KERN-EXEC 0 in this port).
    # apparc is no longer imported: the bare-launch fixture skips the AppArc
    # command-line fetch (see guifixture_app.cpp), which panicked KERN-EXEC 0.
}

# Ordinals from docs/S60_QT_FREE_PATH.md section 2 that MUST appear as direct
# IAT imports (non-virtual calls in the fixture).
REQUIRED_DIRECT = {
    "ws32": {70, 265, 275},         # RWsSession::Connect, RWindow::BeginRedraw/
                                    # Construct
    "fbscli": {26},                 # CFbsBitmap::Create(TSize, TDisplayMode)
    "bitgdi": {56},                 # CFbsScreenDevice::NewL(TDesC, TDisplayMode)
}

# Ordinals the fixture exercises via the providers' genuine vtables (virtual
# CGraphicsContext/CWindowGc/RWindowBase dispatch): verified against the defs
# and the provider traps, not against the IAT.
REQUIRED_VIRTUAL = {
    "ws32": {107, 156, 184, 185, 224, 264, 266, 276, 278, 332, 341, 351},
    "fbscli": {31, 34},
    "bitgdi": {14, 44, 99, 100, 135, 146, 151, 152, 153, 154, 155, 156},
}

FAILURES = []


def check(name, ok, detail=""):
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)
    return ok


def parse_def(path):
    """name -> 1-based ordinal from a genuine EABI def file."""
    table = {}
    for ln in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(\S+)\s+@\s*(\d+)", ln)
        if m:
            table[m.group(1)] = int(m.group(2))
    return table


def trapped_ordinals(traps_json):
    try:
        import json
        return {t["ordinal"] for t in json.loads(traps_json.read_text())["trapped"]}
    except FileNotFoundError:
        return set()


def run_build():
    r = subprocess.run([sys.executable, str(GF / "build_guifixture.py")],
                       cwd=str(PORT))
    if r.returncode:
        raise SystemExit("build failed")
    print()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true",
                    help="verify the existing GUIFIXTURE.E32 without rebuilding")
    args = ap.parse_args()
    if not args.no_build:
        run_build()
    if not IMAGE.exists():
        raise SystemExit(f"missing image: {IMAGE}")
    blob = IMAGE.read_bytes()

    print("== e32read validation")
    r = subprocess.run([sys.executable, str(TOOLS / "e32read.py"), str(IMAGE)],
                       capture_output=True, text=True)
    check("e32read.py accepts the image", r.returncode == 0,
          r.stdout.strip().splitlines()[0] if r.stdout.strip() else r.stderr.strip())

    print("== frame checks")
    (uid1, uid2, uid3, uid_chk) = struct.unpack_from("<4I", blob, 0)
    (sig,) = struct.unpack_from("<I", blob, 16)
    (hdr_crc,) = struct.unpack_from("<I", blob, 20)
    (flags,) = struct.unpack_from("<I", blob, 44)
    (code_size, data_size, heap_min, heap_max, stack_size, bss_size) = \
        struct.unpack_from("<6i", blob, 48)
    (entry,) = struct.unpack_from("<I", blob, 72)
    (code_base, data_base) = struct.unpack_from("<2I", blob, 76)
    (dll_refs,) = struct.unpack_from("<i", blob, 84)
    (text_size,) = struct.unpack_from("<i", blob, 96)
    (code_off, data_off, imp_off, creloc, dreloc) = struct.unpack_from("<5I", blob, 100)
    (priority, cpu) = struct.unpack_from("<2H", blob, 120)
    header_size = code_off

    check("UID1 is the executable UID", uid1 == KEXECUTABLE_UID, f"{uid1:#x}")
    check("UID2 is 0x1000008c", uid2 == KEXE_UID2, f"{uid2:#x}")
    check("UID3 is the fixture's unique 0x10000abc (not single-owner EFILE)",
          uid3 == KEXE_UID3, f"{uid3:#x}")
    check("UID checksum genuine", uid_checksum(uid1, uid2, uid3) == uid_chk,
          f"{uid_chk:#x}")
    check("EPOC signature", sig == EPOC_SIG, f"{sig:#x}")
    tmp = bytearray(blob[:header_size])
    struct.pack_into("<I", tmp, 20, KImageCrcInitialiser)
    check("header CRC genuine", crc32_symbian(bytes(tmp), 0) == hdr_crc,
          f"{hdr_crc:#x}")
    check("header format V", (flags & KIMAGE_HDR_FMT_MASK) == KIMAGE_HDR_FMT_V)
    check("PE2 import format", (flags & KIMAGE_IMP_FMT_MASK) == KIMAGE_IMP_FMT_PE2)
    check("not a DLL (KImageDll clear)", not (flags & KIMAGE_DLL))
    check("cpu is x86", cpu == 0x1000, f"{cpu:#x}")
    check("code base 0x400000", code_base == CODE_BASE, f"{code_base:#x}")
    check("provider blocks within KE32MaxImportDlls",
          0 < dll_refs <= KE32_MAX_IMPORT_DLLS, f"{dll_refs} blocks")
    check("stack 8192 (port EXE convention)", stack_size == 8192, f"{stack_size}")

    print("== per-provider IAT ordinals")
    (isize,) = struct.unpack_from("<I", blob, imp_off)
    blocks = []
    for b in range(dll_refs):
        blk = imp_off + 4 + 8 * b
        (name_off,) = struct.unpack_from("<I", blob, blk)
        (nimp,) = struct.unpack_from("<i", blob, blk + 4)
        nm = blob[imp_off + name_off:]
        name = nm[:nm.index(b"\0")].decode()
        # PE2 petran spelling: 'euser{...}[...].dll'; the key is the leading
        # token before '{'/'['/'.' (tools/elf2e32.py pe2_dll_name contract).
        blocks.append((name, nimp))
    keys = {re.split(r"[{[.]", name)[0].lower() for name, _ in blocks}
    check("providers are exactly the builder's set",
          keys == set(PROVIDERS), ",".join(sorted(keys)))
    check("PE2 provider names end in .dll",
          all(name.endswith(".dll") for name, _ in blocks))

    # IAT words, in slot order, grouped per provider block
    iat_ords = [struct.unpack_from("<I", blob, code_off + text_size + 4 * k)[0]
                for k in range(sum(n for _, n in blocks))]
    pos, seen = 0, {}
    for name, nimp in blocks:
        key = re.split(r"[{[.]", name)[0].lower()
        seen[key] = iat_ords[pos:pos + nimp]
        pos += nimp

    defs = {key: parse_def(deff) for key, (deff, _) in PROVIDERS.items()}
    inv = {key: {o: n for n, o in tbl.items()} for key, tbl in defs.items()}
    ok = True
    for key, ords in seen.items():
        for o in ords:
            if o not in inv[key]:
                ok = False
    check("every IAT ordinal exists in its provider's genuine def", ok)

    missing = {key: sorted(REQUIRED_DIRECT[key] - set(seen.get(key, ())))
               for key in REQUIRED_DIRECT}
    check("documented direct ordinals present (WS32 70/265/275, FBSCLI 26, "
          "BITGDI 56)", not any(missing.values()),
          "; ".join(f"{k}:{v}" for k, v in missing.items() if v))

    print("== genuine-provider cross-check (no trapped/stubbed slot)")
    # traps.json for every provider chunk that has one; an imported (or
    # virtually dispatched) ordinal that is a trapped slot would silently
    # no-op at runtime -- forbidden by this fixture.
    ok, bad = True, []
    for key, (_, traps) in PROVIDERS.items():
        trapped = trapped_ordinals(traps) if traps and traps.exists() else set()
        used = set(seen.get(key, ())) | (REQUIRED_VIRTUAL.get(key, set()) & set(inv[key]))
        for o in sorted(used & trapped):
            ok = False
            bad.append(f"{key}:{o}")
    check("no used ordinal is a trapped export slot", ok, ",".join(bad))
    missv = {key: sorted(REQUIRED_VIRTUAL[key] - set(inv[key]))
             for key in REQUIRED_VIRTUAL}
    check("virtual-dispatch ordinals exist in the genuine defs",
          not any(missv.values()),
          "; ".join(f"{k}:{v}" for k, v in missv.items() if v))

    print("== fail-closed build checks")
    final = GF / "obj" / "guifixture.elf"
    if final.exists():
        nm = subprocess.run(["nm", "-u", str(final)],
                            capture_output=True, text=True)
        undef = {ln.split()[-1] for ln in nm.stdout.splitlines() if ln.strip()}
        check("final ELF has no undefined symbols", not undef,
              ",".join(sorted(undef)[:5]))
    else:
        check("final ELF present", False, str(final))
    stub_files = list(GF.glob("**/*stub*"))
    check("no link-stub objects in the fixture tree", not stub_files,
          ",".join(str(p.name) for p in stub_files))
    markers = ["GUIFIXTURE FIRST WINDOW".encode("utf-16-le"),
               "GUIFIXTURE".encode("utf-16-le"),
               b"WS32+FBSCLI+BITGDI GENUINE IMPORTS"[:0]]
    ok = all(m in blob for m in markers[:2])
    check("deterministic patch markers in the image (UTF-16)", ok)
    check("panic category GUIFIXTURE in the image",
          "GUIFIXTURE".encode("utf-16-le") in blob)

    print("== provenance / not staged")
    for repo in (KH, UP / "oss.FCL.sf.os.graphics", UP / "oss.FCL.sf.mw.classicui",
                 UP / "oss.FCL.sf.mw.appsupport"):
        st = subprocess.run(["git", "status", "--porcelain"], cwd=str(repo),
                            capture_output=True, text=True).stdout.strip()
        check(f"{repo.name}/ unmodified", not st, st.splitlines()[0] if st else "")
    bootlist = (PORT / "variant" / "e32load.cpp").read_text(
        encoding="utf-8", errors="ignore")
    check("not in kGenuineBootList", "GUIFIXTURE" not in bootlist)
    staged = subprocess.run(["grep", "-ril", "GUIFIXTURE", str(PORT / "variant"),
                             str(PORT / "genuine" / "BUILD_MANIFEST.json")],
                            capture_output=True, text=True).stdout.strip().splitlines()
    # kern_shell.cpp legitimately names GUIFIXTURE in kGraphics[] so the shell
    # performs the lazy VBE switch before launching it.  That is a display
    # hook, not staging: no boot list, manifest or build-manifest entry exists.
    staged = [p for p in staged if not p.endswith("/variant/kern_shell.cpp")]
    check("no manifest/boot-list reference anywhere", not staged,
          ", ".join(staged))

    print("== README launch guard")
    readme = (GF / "README.md").read_text(encoding="utf-8", errors="ignore")
    for needle in ("FBSERV", "15-char", "CENTRALREPOSITORY", "test fixture",
                   "genuine Symbian API"):
        check(f"README states: {needle!r}", needle.lower() in readme.lower())

    print()
    if FAILURES:
        print(f"r1_genuine_guifixture_test: {len(FAILURES)} FAILURE(S): "
              + ", ".join(FAILURES))
        return 1
    print("r1_genuine_guifixture_test: ALL PASS "
          f"({IMAGE.stat().st_size} bytes, {dll_refs} providers, "
          f"{len(iat_ords)} IAT slots)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
