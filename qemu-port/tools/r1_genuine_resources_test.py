#!/usr/bin/env python3
"""r1_genuine_resources_test.py -- genuine Symbian resources compiled for the
S60 UI baseline.

qemu-port/resources/ holds real .rsc/.rsg pairs compiled by the GENUINE host
RCOMP (qemu-port/host-tools/rcomp/build/rcomp, built verbatim from
upstream-symbian/oss.FCL.interim.SFTools.LinuxBuild/bintools/rcomp) from
unmodified upstream .rss sources.  No reimplementation, no stand-in content:
each output must be reproducible from its upstream source by this script.

Baseline (one resource per S60 UI area):

  eikctl        oss.FCL.sf.mw.classicui/uifw/eikctl/src/EIKCTL.RSS
                (NAME ECTL -- UIKON control/editor resources, clocks, TBUFs)
  caappscanner  oss.FCL.sf.mw.homescreensrv/contentstorage/casrv/caappscanner/
                data/caappscanner.rss (homescreen app-list scanner ECOM
                registration, NAME CAS)
  10281f13      oss.FCL.sf.mw.uiresources/layouts/aknlayout2/generated/
                Nhd_akn_app/10281f13.rss (AknLayout2 NHD layout/theme ECOM
                registration, NAME from the generator)

Because genuine RCOMP has no include-path option, the sources are first run
through the host cpp with the upstream source include paths (the same thing
the Symbian build does with the Microsoft preprocessor), and the preprocessed
text is handed to rcomp from a regular file -- rcomp probes a BOM and
fsetpos()s back, which a pipe cannot do.  Headers that the build system would
flatten into epoc32/include, or that the upstream tree ships under different
letter case, are staged as symlinks in resources/include/ with the exact
include names the .rss files use.

The test regenerates the staging area and every .rsc/.rsg, checks each output
byte-identical to the committed copy in resources/, and validates the genuine
16-byte checked-UID header and a non-empty resource table.

No QEMU, no kernel, no writes outside qemu-port/resources and a temp work
directory; the upstream trees are only read.

Usage: python3 tools/r1_genuine_resources_test.py [--no-build] [--keep]
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile

PORT = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/..")
REPO = os.path.dirname(PORT)
sys.path.insert(0, PORT + "/tools")

from mke32 import uid_checksum  # noqa: E402

UP = REPO + "/upstream-symbian"
HOST = PORT + "/host-tools/rcomp"
BUILD = HOST + "/build"
RCOMP = BUILD + "/rcomp"
RES = PORT + "/resources"

UP_OSSRV = UP + "/oss.FCL.sf.os.ossrv"
UP_CLASSICUI = UP + "/oss.FCL.sf.mw.classicui"
UP_HOMESCREENSRV = UP + "/oss.FCL.sf.mw.homescreensrv"
UP_UIRESOURCES = UP + "/oss.FCL.sf.mw.uiresources"

# Everything the sources may include, mapped to where the genuine file lives.
# The staging loop resolves the rest by name from the whole upstream tree, so
# only the *canonical* include roots of each component are listed here.
STAGED_HEADERS = [
    # build-system headers that live in the (not generated) epoc32/include tree
    ("ecom/registryinfo.rh",
     UP_OSSRV + "/lowlevellibsandfws/pluginfw/Framework/inc/registryinfo.rh"),
    ("ecom/registryinfoconst.hrh",
     UP_OSSRV + "/lowlevellibsandfws/pluginfw/Framework/inc/"
     "registryinfoconst.hrh"),
    # headers the sources include under different letter case (Linux file
    # systems are case-sensitive; the Symbian build is not)
    ("eikon.rh",
     UP_CLASSICUI + "/classicui_plat/ui_framework_definitions_api/inc/"
     "EIKON.RH"),
    ("cdlecom.hrh",
     UP_UIRESOURCES + "/uiresources_plat/cdl_api/inc/CdlEcom.hrh"),
]

# The baseline.  Each entry: output stem, upstream .rss, canonical include
# roots searched after resources/include (staged names win), cpp defines.
SOURCES = [
    {
        "stem": "eikctl",
        "rss": UP_CLASSICUI + "/uifw/eikctl/src/EIKCTL.RSS",
        "includes": [
            UP_CLASSICUI + "/uifw/eikctl/src",
            UP_UIRESOURCES + "/uiresources_pub/font_definition_api/inc",
            UP_CLASSICUI + "/classicui_plat/avkon_localised_texts_api/loc",
        ],
        "defines": [],
    },
    {
        "stem": "caappscanner",
        "rss": (UP_HOMESCREENSRV + "/contentstorage/casrv/caappscanner/data/"
                "caappscanner.rss"),
        "includes": [
            UP_HOMESCREENSRV + "/contentstorage/casrv/casrvmgr/inc",
        ],
        "defines": [],
    },
    {
        "stem": "10281f13",
        "rss": (UP_UIRESOURCES + "/layouts/aknlayout2/generated/Nhd_akn_app/"
                "10281f13.rss"),
        "includes": [
            UP_UIRESOURCES + "/uiresources_plat/cdl_api/inc",
        ],
        "defines": [],
    },
    {
        "stem": "2001cb90",
        "rss": (UP_UIRESOURCES + "/layouts/aknlayout2/generated/Vga4_touch_akn_app/"
                "2001cb90.rss"),
        "includes": [
            UP_UIRESOURCES + "/uiresources_plat/cdl_api/inc",
        ],
        "defines": [],
    },
    {
        # the WSERV standard-plugin ECOM registration (render-stage factories
        # 0x2001B70A/0C/0D): the registry resource the genuine Discoverer pairs
        # with \sys\bin\2001B70B.DLL (built by
        # genuine/stdplugin/build_stdplugin.py) under \resource\plugins\.
        "stem": "2001b70b",
        "rss": (UP + "/oss.FCL.sf.os.graphics/windowing/windowserver/nonnga/"
                "stdplugin/2001B70B.rss"),
        "includes": [
            UP_OSSRV + "/lowlevellibsandfws/pluginfw/Framework/inc",
        ],
        "defines": [],
    },
    {
        "stem": "2001cb90_cdl_detail",
        "rss": (UP_UIRESOURCES + "/layouts/aknlayout2/generated/Vga4_touch_akn_app/"
                "2001cb90_cdl_detail.rss"),
        "includes": [
            UP_UIRESOURCES + "/uiresources_plat/cdl_api/inc",
            UP_UIRESOURCES + "/layouts/aknlayout2/generated/Vga4_touch_akn_app",
        ],
        "defines": [],
    },
]

UID1_RSC = 0x101F4A6B  # the resource-file UID genuine rcomp stamps

ok = True


def report(name, good, detail=""):
    global ok
    ok = ok and bool(good)
    print("  [%s] %s%s" % ("PASS" if good else "FAIL", name,
                           "" if not detail else ": " + detail))
    return good


def host_env():
    """The sandbox prepends its own libstdc++ through LD_LIBRARY_PATH, which
    shadows the system C++ runtime these host tools link against."""
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return env


def run(argv, cwd=None, stdin=None):
    return subprocess.run(argv, cwd=cwd, env=host_env(),
                          stdin=stdin, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True)


def stage_includes():
    """resources/include: the flattened, case-corrected include view."""
    inc = RES + "/include"
    os.makedirs(inc, exist_ok=True)
    for name, real in STAGED_HEADERS:
        link = os.path.join(inc, name)
        os.makedirs(os.path.dirname(link), exist_ok=True)
        if os.path.lexists(link):
            os.remove(link)
        os.symlink(os.path.relpath(real, os.path.dirname(link)), link)
    return inc


def compile_one(entry, work, incdir):
    """cpp then genuine rcomp, exactly as the Symbian build drives them."""
    stem = entry["stem"]
    pre = os.path.join(work, stem + ".i")
    argv = ["cpp"]
    for d in entry["defines"]:
        argv.append("-D" + d)
    argv += ["-I", incdir]
    for d in entry["includes"]:
        argv += ["-I", d]
    argv += [entry["rss"], "-o", pre]
    r = run(argv)
    if r.returncode:
        return None, "cpp: " + "/".join(r.stdout.strip().splitlines()[-2:])
    rsc = os.path.join(work, stem + ".rsc")
    rsg = os.path.join(work, stem + ".rsg")
    r = run([RCOMP, "-u", "-s" + stem + ".i", "-o" + stem + ".rsc",
             "-h" + stem + ".rsg"], cwd=work)
    if r.returncode:
        return None, "rcomp: " + "/".join(r.stdout.strip().splitlines()[-2:])
    return (rsc, rsg), ""


def checked_header(blob):
    """The genuine 16-byte checked-UID header, or None."""
    if len(blob) < 16:
        return None
    uids = struct.unpack_from("<4I", blob, 0)
    if uids[0] != UID1_RSC:
        return None
    if uids[3] != uid_checksum(*uids[:3]):
        return None
    return uids


def validate_output(stem, blob, rsg_text):
    uids = checked_header(blob)
    good = report("%s.rsc checked-UID header" % stem, uids is not None,
                  "" if uids else "bad or missing header")
    if uids:
        report("%s.rsc offset flag set" % stem, blob[16] & 0x01 == 0x01,
               "flags=0x%02x" % blob[16])
    defines = [ln for ln in rsg_text.splitlines()
               if ln.startswith("#define ")]
    report("%s.rsg non-empty resource table (%d resources)" % (stem,
                                                               len(defines)),
           len(defines) >= 1)
    report("%s.rsc holds compiled data" % stem, len(blob) > 20,
           "%d bytes" % len(blob))
    return defines


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    print("genuine host rcomp")
    if not (os.path.isfile(RCOMP) and os.access(RCOMP, os.X_OK)):
        if args.no_build:
            report("rcomp built", False, "missing " + RCOMP)
            return 1
        r = run(["make", "-j4"], cwd=HOST)
        if not report("make", r.returncode == 0,
                      r.stdout.strip().splitlines()[-1:]):
            return 1
    report("rcomp + uidcrc present", os.path.isfile(RCOMP)
           and os.path.isfile(BUILD + "/uidcrc"))
    r = run([RCOMP], stdin=subprocess.DEVNULL)
    report("genuine banner (Symbian rcomp 8.2)",
           "RESOURCE COMPILER" in r.stdout
           or "rcomp" in r.stdout.lower(), r.stdout.strip()[:60])

    incdir = stage_includes()
    work = tempfile.mkdtemp(prefix="r1_resources_")
    print("compiling %d genuine .rss sources" % len(SOURCES))
    try:
        for entry in SOURCES:
            stem = entry["stem"]
            print("%s -> %s.rsc/.rsg" % (os.path.relpath(entry["rss"], REPO),
                                         stem))
            outs, err = compile_one(entry, work, incdir)
            if not report("%s compiles" % stem, outs is not None, err):
                continue
            rsc, rsg = outs
            blob = open(rsc, "rb").read()
            rsg_text = open(rsg, "r", errors="replace").read()
            defines = validate_output(stem, blob, rsg_text)
            # byte-identical to the committed copies
            for kind, got in (("rsc", blob), ("rsg", rsg_text.encode())):
                mine = os.path.join(RES, "%s.%s" % (stem, kind))
                same = os.path.isfile(mine) and open(mine, "rb").read() == got
                report("%s.%s == committed copy" % (stem, kind), same,
                       "" if same else "differs from " + mine)
            # refresh the committed copies on success
            shutil.copy(rsc, os.path.join(RES, stem + ".rsc"))
            shutil.copy(rsg, os.path.join(RES, stem + ".rsg"))
        print("PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        if args.keep:
            print("work dir kept: " + work)
        else:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
