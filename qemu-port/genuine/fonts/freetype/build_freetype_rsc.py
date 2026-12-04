#!/usr/bin/env python3
"""build_freetype_rsc.py -- build the GENUINE ECOM registration resource
FREETYPE.RSC for the FreeType rasterizer plugin DLL freetype.dll.

Genuine ECOM scans <drive>:\\resource\\plugins\\* and pairs each registration
.rsc with a DLL by base name (Discoverer.h:39, Discoverer.cpp:45,
EComEntryBase.cpp:58-75, RegistryData_port.cpp:1986-1988): the registration
resource for freetype.dll must therefore be named freetype.rsc.

Source is the unmodified upstream FreeType plugin registration RSS
  oss.FCL.sf.os.textandloc/fontservices/freetypefontrasteriser/src/freetype.rss
(compiled upstream by the FREETYPE.MMP START RESOURCE block as freetype.rsc
under SYMBIAN_SECURE_ECOM).  Its UIDs:
  dll_uid          0x100012A7  (FREETYPE.MMP UID3, FREETYPE.DLL's UID3)
  interface_uid    0x101F7F5D  (KUidOpenFontRasterizerPlunginInterface,
                                FBSTOP.CPP:194)
  implementation_uid 0x101F7F5E

Compiled with the in-tree rcomp conventions used by the other genuine
resource builds (genuine/avkon/build_akninit_rsc.py): gcc -E pre-pass,
then the genuine host rcomp (-u).  Intermediates live ONLY under
genuine/fonts/freetype/obj/freetype_rsc*; the deliverable is
genuine/build/FREETYPE.RSC.

Usage (from qemu-port/):
  python3 genuine/fonts/freetype/build_freetype_rsc.py
"""
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent     # qemu-port/genuine/fonts/freetype
PORT = HERE.parent.parent.parent           # qemu-port
REPO = PORT.parent
GENUINE = PORT / "genuine"
OBJ = HERE / "obj" / "freetype_rsc"
BUILD = GENUINE / "build"

RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"
TEXTANDLOC = REPO / "upstream-symbian" / "oss.FCL.sf.os.textandloc"
FT = TEXTANDLOC / "fontservices" / "freetypefontrasteriser"
RSS = FT / "src" / "freetype.rss"
PLUGINFW = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
            "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc")

# UIDs the genuine source declares (freetype.rss + FREETYPE.MMP)
K_DLL_UID = 0x100012A7          # dll_uid (freetype.dll's UID3, FREETYPE.MMP)
K_IFACE_UID = 0x101F7F5D         # KUidOpenFontRasterizerPlunginInterface
K_IMPL_UID = 0x101F7F5E          # the FreeType rasterizer implementation
K_ECOM_RESOURCE_FILE = 0x101F747D  # registryinfoconst.hrh


def run(*args, **kw):
    env = dict(os.environ)
    # the harness LD_LIBRARY_PATH points at an incompatible libstdc++ that
    # breaks both gcc and the host rcomp binary
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout + r.stderr)
    return r


def stage_include_tree():
    """Stage the .rss include closure into obj/freetype_rsc/inc.

    freetype.rss pulls <../ecom/registryinfo.rh>; registryinfo.rh needs
    <ecom/registryinfoconst.hrh>.  The staged tree reproduces the genuine
    include layout with unmodified upstream copies.
    """
    inc = OBJ / "inc"
    (inc / "ecom").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PLUGINFW / "registryinfoconst.hrh",
                    inc / "ecom" / "registryinfoconst.hrh")
    # freetype.rss includes <ecom/registryinfo.rh> (no ../ prefix), so the
    # header goes to inc/ecom/registryinfo.rh; its own
    # <ecom/registryinfoconst.hrh> then resolves from the same -I inc root.
    shutil.copyfile(PLUGINFW / "registryinfo.rh",
                    inc / "ecom" / "registryinfo.rh")
    return inc


def main():
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    if not RSS.exists():
        raise SystemExit(f"genuine source missing: {RSS}")
    OBJ.mkdir(parents=True, exist_ok=True)
    inc = stage_include_tree()
    pp = OBJ / "freetype_pp.rss"
    rsc = OBJ / "freetype.rsc"
    rsg = OBJ / "freetype.rsg"
    # rcomp has no preprocessor of its own: the reference build runs cpp over
    # the .rss first.  -P drops the #line markers, -C keeps comments out of
    # the way of the lexer.
    r = run("gcc", "-E", "-x", "c", "-P", f"-I{inc}", str(RSS), "-o", str(pp))
    if r.returncode:
        raise SystemExit(f"[freetype] cpp pre-pass failed for {RSS}")
    r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
    if r.returncode:
        raise SystemExit(f"[freetype] rcomp failed for {RSS}")
    data = rsc.read_bytes()
    # compiled .rsc header: uid1, uid2, uid3 (little-endian)
    uid2 = struct.unpack_from("<I", data, 4)[0]
    if uid2 != K_ECOM_RESOURCE_FILE:
        raise SystemExit(f"[freetype] bad uid2 {uid2:#010x}, expected "
                         f"{K_ECOM_RESOURCE_FILE:#010x}")
    body = data[12:]
    for name, uid in (("dll_uid", K_DLL_UID),
                      ("interface_uid", K_IFACE_UID),
                      ("implementation_uid", K_IMPL_UID)):
        needle = struct.pack("<I", uid)
        if body.find(needle) < 0:
            raise SystemExit(f"[freetype] {name} {uid:#010x} missing from "
                             f"compiled resource")
    out = BUILD / "FREETYPE.RSC"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"[freetype] rcomp {RSS.name} -> {out} ({len(data)} bytes)")
    print(f"[freetype] uid2 {K_ECOM_RESOURCE_FILE:#010x} (ECOM_RESOURCE_FILE); "
          f"dll_uid {K_DLL_UID:#010x}, interface_uid {K_IFACE_UID:#010x} "
          f"(KUidOpenFontRasterizerPlunginInterface), "
          f"implementation_uid {K_IMPL_UID:#010x}")


if __name__ == "__main__":
    main()
