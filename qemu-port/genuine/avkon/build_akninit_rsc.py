#!/usr/bin/env python3
"""build_akninit_rsc.py -- build the GENUINE ECOM registration resource
AKNINIT.RSC for the AvKon plugin DLL akninit.dll.

Genuine ECOM scans <drive>:\\resource\\plugins\\* and pairs each registration
.rsc with a DLL by base name (Discoverer.h:39, Discoverer.cpp:45,
EComEntryBase.cpp:58-75, RegistryData_port.cpp:1986-1988): the registration
resource for akninit.dll must therefore be named akninit.rsc.

Source is the unmodified upstream AvKon plugin registration RSS
  oss.FCL.sf.mw.classicui/uifw/AvKon/initsrc/100056C8.rss
whose START RESOURCE block (initsrc/akninit.mmp:54-56) retargets
100056C8.rss to akninit.rsc under SYMBIAN_SECURE_ECOM.

Compiled with the in-tree rcomp conventions used by the other genuine
resource builds (genuine/avkon/build_avkon.py generate_rsg,
genuine/eikdlg/build_eikdlg.py generate_eikcdlg_rsg): gcc -E pre-pass,
then the genuine host rcomp (-u).  Intermediates live ONLY under
genuine/avkon/obj/akninit_rsc*; the deliverable is genuine/build/AKNINIT.RSC.

Usage (from qemu-port/):
  python3 genuine/avkon/build_akninit_rsc.py
"""
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/avkon
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
GENUINE = PORT / "genuine"
OBJ = HERE / "obj" / "akninit_rsc"
BUILD = GENUINE / "build"

RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.mw.classicui"
AVKON = UP / "uifw" / "AvKon"
RSS = AVKON / "initsrc" / "100056C8.rss"
INITINC = AVKON / "initinc"                      # AKNINIT.HRH
UIF = UP / "commonuisupport" / "uilaf" / "inc"   # uikon.hrh, pluginuid.hrh
PLUGINFW = (REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
            "lowlevellibsandfws" / "pluginfw" / "Framework" / "inc")

# UIDs the genuine source declares (100056C8.rss + AKNINIT.HRH + uikon.hrh)
K_DLL_UID = 0x100056C8          # dll_uid (akninit.dll's UID3, akninit.mmp:19)
K_IFACE_UID = 0x10004CC1        # KUidUikonLibraryValue (uikon.hrh:25)
K_IMPL_UID = 0x10232239         # KAknInitImplUid (AKNINIT.HRH:16)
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
    """Stage the .rss include closure into obj/akninit_rsc/inc.

    100056C8.rss pulls <../ecom/registryinfo.rh>, <uikon.hrh> and
    "AKNINIT.HRH".  registryinfo.rh needs <ecom/registryinfoconst.hrh>;
    uikon.hrh needs <uiklaf/private/pluginuid.hrh>, which upstream keeps at
    uilaf/inc/pluginuid.hrh.  The staged tree reproduces those genuine
    include layouts with unmodified upstream copies (byte-identical to the
    casefold headers under genuine/ecom/inc and genuine/avkon/inc).
    """
    inc = OBJ / "inc"
    (inc / "ecom").mkdir(parents=True, exist_ok=True)
    (OBJ / "ecom").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(PLUGINFW / "registryinfoconst.hrh",
                    inc / "ecom" / "registryinfoconst.hrh")
    # -I inc resolves <../ecom/registryinfo.rh> as inc/../ecom/registryinfo.rh
    shutil.copyfile(PLUGINFW / "registryinfo.rh",
                    OBJ / "ecom" / "registryinfo.rh")
    shutil.copyfile(UIF / "uikon.hrh", inc / "uikon.hrh")
    uiklaf = inc / "uiklaf" / "private"
    uiklaf.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(UIF / "pluginuid.hrh", uiklaf / "pluginuid.hrh")
    return inc


def main():
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    if not RSS.exists():
        raise SystemExit(f"genuine source missing: {RSS}")
    OBJ.mkdir(parents=True, exist_ok=True)
    inc = stage_include_tree()
    pp = OBJ / "akninit_pp.rss"
    rsc = OBJ / "akninit.rsc"
    rsg = OBJ / "akninit.rsg"
    # rcomp has no preprocessor of its own: the reference build runs cpp over
    # the .rss first.  -P drops the #line markers, -C keeps comments out of
    # the way of the lexer.
    r = run("gcc", "-E", "-x", "c", "-P", f"-I{inc}", f"-I{INITINC}",
            str(RSS), "-o", str(pp))
    if r.returncode:
        raise SystemExit(f"[akninit] cpp pre-pass failed for {RSS}")
    r = run(RCOMP, "-u", f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
    if r.returncode:
        raise SystemExit(f"[akninit] rcomp failed for {RSS}")
    data = rsc.read_bytes()
    # compiled .rsc header: uid1, uid2, uid3 (little-endian)
    uid2 = struct.unpack_from("<I", data, 4)[0]
    if uid2 != K_ECOM_RESOURCE_FILE:
        raise SystemExit(f"[akninit] bad uid2 {uid2:#010x}, expected "
                         f"{K_ECOM_RESOURCE_FILE:#010x}")
    body = data[12:]
    for name, uid in (("dll_uid", K_DLL_UID),
                      ("interface_uid", K_IFACE_UID),
                      ("implementation_uid", K_IMPL_UID)):
        needle = struct.pack("<I", uid)
        if body.find(needle) < 0:
            raise SystemExit(f"[akninit] {name} {uid:#010x} missing from "
                             f"compiled resource")
    out = BUILD / "AKNINIT.RSC"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    print(f"[akninit] rcomp {RSS.name} -> {out} ({len(data)} bytes)")
    print(f"[akninit] uid2 {K_ECOM_RESOURCE_FILE:#010x} (ECOM_RESOURCE_FILE); "
          f"dll_uid {K_DLL_UID:#010x}, interface_uid {K_IFACE_UID:#010x} "
          f"(KUidUikonLibraryValue), implementation_uid {K_IMPL_UID:#010x} "
          f"(KAknInitImplUid)")


if __name__ == "__main__":
    main()
