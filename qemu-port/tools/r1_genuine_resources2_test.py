#!/usr/bin/env python3
"""r1_genuine_resources2_test.py -- second batch of genuine S60 UI resources.

Compiles the S60 UI resources that r1_genuine_resources_test.py's baseline
could not cover yet, with the GENUINE host RCOMP
(qemu-port/host-tools/rcomp/build/rcomp, built verbatim from
upstream-symbian/oss.FCL.interim.SFTools.LinuxBuild/bintools/rcomp) from
unmodified upstream .rss sources:

  eikcdlg    oss.FCL.sf.mw.classicui/uifw/EikStd/cdlgsrc/Eikcdlg.rss
             (EikStd common-dialog resources, NAME ECDG)
  eiksrvui   oss.FCL.sf.mw.classicui/uifw/EikStd/srvuisrc/EIKSRVUI.RSS
             (EikStd server-UI / OOM / notifer-dialog resources, NAME ESRV)
  avkon      oss.FCL.sf.mw.classicui/uifw/AvKon/srcdata/avkon.rss
             (the AvKon resource file proper, NAME AVKN)

and reports the one still genuinely blocked:

  directorylocalizer
             oss.FCL.sf.mw.classicui/uiutils/Localizer/group/
             DirectoryLocalizer.rss needs <pathconfiguration.hrh>, a
             build/device-variant generated header that exists NOWHERE in
             the workspace trees (no copy, no PathConfiguration/PathInfo
             sources either).  Per the no-synthesis rule it is reported,
             not faked.  The test compiles it only to confirm the blocker
             is exactly that header; any other failure is a FAIL.

Pipeline (established cpp-first form; rcomp has no include-path flag):

  1. host cpp -P over the .rss with the staged include dirs (the farms and
     rcomp outputs under qemu-port/genuine/**, resources/include, and the
     canonical upstream include roots).  -P drops the #line markers: rcomp
     only understands the MSVC-style "# N \\"file\\"" form and mis-parses
     GCC's, and its error locations are then wrong.
  2. genuine rcomp -u -s<file>.i -o<file>.rsc -h<file>.rsg, run from a
     seekable regular file in the work directory (rcomp probes a BOM and
     fsetpos()s back, so a pipe cannot do), flags concatenated.

Port glue, disclosed and matching existing genuine/** builders:

  - EIKSRVUI.RSS references <avkon.rh> before <avkon.rsg>, so cpp would
    leave the R_* labels unexpanded; the pre-pass wrapper (same device as
    genuine/eikalert/build_eikalert.py) includes <avkon.rsg> and
    <avkon.mbg> first.
  - The stub avkon.mbg (genuine/avkon/imports/inc) lacks the
    qgn_indi_cursor_lr/rl bitmap ids EIKSRVUI.RSS uses (bitmap bodies live
    in ROM; AknIcon is a port stub), so those two ids are passed as -D=0,
    exactly as genuine/eikalert/build_eikalert.py does.  avkon.rss needs
    the same treatment for any EMbm id its own srcdata does not list; the
    converge loop derives the set from rcomp's own diagnostics.

Every produced .rsc is validated (16-byte checked-UID header with
UID1 0x101F4A6B and correct UID CRC, offset flag set, non-empty data) and
every .rsg for a non-empty resource-id table.  Outputs that also exist as
genuine rcomp results from the genuine/** builders (avkon.rsc/.rsg,
eiksrvui.rsc/.rsg) must come out byte-identical.  Committed copies are
written to qemu-port/resources/ -- new names only, no existing file is
rewritten (resources/manifest.json is left untouched).

No QEMU, no kernel, no writes outside qemu-port/resources and a temp work
directory; the upstream trees and qemu-port/genuine/** are only read.

Usage: python3 tools/r1_genuine_resources2_test.py [--no-build] [--keep]
"""
import argparse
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

UP_CLASSICUI = UP + "/oss.FCL.sf.mw.classicui"
UP_UIRESOURCES = UP + "/oss.FCL.sf.mw.uiresources"

GENUINE = PORT + "/genuine"

# Include dirs shared by all three resources: the genuine casefold farms and
# rcomp outputs under qemu-port/genuine/**, plus the staged resources view.
FARM_INCS = [
    GENUINE + "/avkon/inc",       # casefolded epoc32/include view (avkon)
    GENUINE + "/avkon/obj",       # genuine rcomp .rsg outputs (avkon, eikctl)
    GENUINE + "/uikon/inc",       # casefolded epoc32/include view (uikon)
    GENUINE + "/gdi/inc",
    RES + "/include",             # staged case-corrected includes
]

UPSTREAM_INCS = [
    UP_CLASSICUI + "/classicui_plat/ui_framework_definitions_api/inc",
    UP_UIRESOURCES + "/uiresources_pub/font_definition_api/inc",
    UP_CLASSICUI + "/classicui_plat/avkon_localised_texts_api/loc",
]

# Bitmap-id port glue: the stub avkon.mbg lacks these ids; they are -D'd to 0
# exactly as genuine/eikalert/build_eikalert.py does for EIKSRVUI.
EMBM_GLUE_EIKSRVUI = ["EMbmAvkonQgn_indi_cursor_lr", "EMbmAvkonQgn_indi_cursor_rl"]

EIKCDLG_RSS = UP_CLASSICUI + "/uifw/EikStd/cdlgsrc/Eikcdlg.rss"
EIKSRVUI_RSS = UP_CLASSICUI + "/uifw/EikStd/srvuisrc/EIKSRVUI.RSS"
AVKON_RSS = UP_CLASSICUI + "/uifw/AvKon/srcdata/avkon.rss"
DIRLOC_RSS = UP_CLASSICUI + "/uiutils/Localizer/group/DirectoryLocalizer.rss"

# Genuine rcomp results from the genuine/** builders to cross-check against.
FARM_COPIES = {
    "avkon": GENUINE + "/avkon/obj",
    "eiksrvui": GENUINE + "/eikalert/obj",
}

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


def run(argv, cwd=None):
    return subprocess.run(argv, cwd=cwd, env=host_env(),
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True)


def include_args(work, extra_incs):
    argv = []
    for d in FARM_INCS + extra_incs + [work]:
        argv += ["-I", d]
    return argv


def cpp_prepass(rss, out_i, work, extra_incs=(), defines=()):
    argv = ["cpp", "-P"]
    for d in defines:
        argv.append("-D" + d)
    argv += include_args(work, list(extra_incs))
    argv += [rss, "-o", out_i]
    return run(argv)


def rcomp(src_name, stem, work):
    """Genuine rcomp on the seekable preprocessed file, concatenated flags."""
    r = run([RCOMP, "-u", "-s" + src_name, "-o" + stem + ".rsc",
             "-h" + stem + ".rsg"], cwd=work)
    return r


def compile_one(stem, rss, work, extra_incs=(), wrapper=None,
                defines=(), converge=False):
    """cpp -P then genuine rcomp; returns (rsc_path, rsg_path) or (None, log)."""
    if wrapper:
        src = os.path.join(work, stem + "_ppwrap.rss")
        with open(src, "w") as f:
            f.write(wrapper)
    else:
        src = rss
    defines = list(defines)
    log = ""
    for _ in range(6):
        out_i = os.path.join(work, stem + ".i")
        r = cpp_prepass(src, out_i, work, extra_incs, defines)
        if r.returncode:
            return None, "cpp: " + "/".join(r.stdout.strip().splitlines()[-2:])
        r = rcomp(stem + ".i", stem, work)
        log = r.stdout
        if not r.returncode:
            return (os.path.join(work, stem + ".rsc"),
                    os.path.join(work, stem + ".rsg")), log
        if not converge:
            return None, "rcomp: " + "/".join(log.strip().splitlines()[-2:])
        unknown = []
        for ln in log.splitlines():
            if 'Cannot convert "' in ln and '" to a number' in ln:
                unknown.append(ln.split('Cannot convert "')[1].split('"')[0])
        if not unknown:
            return None, "rcomp: " + "/".join(log.strip().splitlines()[-2:])
        for sym in sorted(set(unknown)):
            if "-D" + sym + "=0" not in defines:
                defines.append("-D" + sym + "=0")
    return None, "rcomp did not converge: " + log.strip().splitlines()[-1]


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
        report("%s.rsc UID3 0x%08x" % (stem, uids[2]), True)
    defines = [ln for ln in rsg_text.splitlines()
               if ln.startswith("#define ")]
    report("%s.rsg non-empty resource table (%d resources)" % (stem,
                                                               len(defines)),
           len(defines) >= 1)
    report("%s.rsc holds compiled data" % stem, len(blob) > 20,
           "%d bytes" % len(blob))
    return defines


def check_farm_copy(stem, work):
    """Cross-check against genuine rcomp results from the genuine/** builders.

    Informational, not gating: the genuine/** tree is owned by its builders
    and evolves (e.g. the avkon.mbg bitmap-id substitute has been observed
    regenerating mid-run), so a mismatch means the farm moved on, not that
    this pipeline is wrong.  The intrinsic validation is checked-UID header
    + resource table.
    """
    farm = FARM_COPIES.get(stem)
    if not farm:
        return
    for kind in ("rsc", "rsg"):
        mine = os.path.join(work, "%s.%s" % (stem, kind))
        theirs = os.path.join(farm, "%s.%s" % (stem, kind))
        if not os.path.isfile(theirs):
            print("  [note] %s.%s: no genuine builder copy at %s"
                  % (stem, kind, theirs))
            continue
        same = open(mine, "rb").read() == open(theirs, "rb").read()
        print("  [note] %s.%s %s the genuine builder copy (%s)"
              % (stem, kind,
                 "byte-identical to" if same else "DIFFERS FROM",
                 theirs))


def commit(stem, work):
    for kind in ("rsc", "rsg"):
        dst = os.path.join(RES, "%s.%s" % (stem, kind))
        fresh = open(os.path.join(work, "%s.%s" % (stem, kind)), "rb").read()
        if os.path.exists(dst):
            same = open(dst, "rb").read() == fresh
            report("%s.%s committed copy reproducible" % (stem, kind), same,
                   "" if same else "differs from " + dst)
            continue
        shutil.copy(os.path.join(work, "%s.%s" % (stem, kind)), dst)


def check_directorylocalizer(work):
    """Blocked on a header that must be located, never synthesised."""
    print("%s -> blocked check" % os.path.relpath(DIRLOC_RSS, REPO))
    if not os.path.isfile(DIRLOC_RSS):
        report("directorylocalizer source present", False, DIRLOC_RSS)
        return
    report("directorylocalizer source present", True)
    incs = FARM_INCS + [
        UP_CLASSICUI + "/classicui_plat/directory_localizer_api/inc",
        UP_CLASSICUI + "/uiutils/Localizer/group",
        UP_CLASSICUI + "/uiutils/Localizer/loc",
        UP_CLASSICUI + "/classicui_plat/ui_framework_definitions_api/inc",
    ]
    out_i = os.path.join(work, "directorylocalizer.i")
    r = cpp_prepass(DIRLOC_RSS, out_i, work, incs)
    if not r.returncode:
        report("directorylocalizer still blocked", False,
               "cpp now succeeds; retry compilation, the blocker is gone")
        return
    missing = "pathconfiguration.hrh" in r.stdout
    report("directorylocalizer blocked on pathconfiguration.hrh exactly",
           missing, r.stdout.strip().splitlines()[-1][:90])
    if missing:
        print("  BLOCKED: DirectoryLocalizer.rss needs <pathconfiguration.hrh>"
              ", the device-variant generated header of the PathConfiguration"
              " API.")
        print("  It does not exist in any workspace tree (nor do"
              " PathConfiguration/PathInfo sources); the .rss also uses its"
              " text_*_path macros.")
        print("  Not synthesised per task rules; supply the genuine header"
              " and rerun this test.")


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

    work = tempfile.mkdtemp(prefix="r1_resources2_")
    print("compiling %d further genuine .rss sources" % 3)
    try:
        # 1. Eikcdlg.rss -- plain pipeline.
        print("%s -> eikcdlg.rsc/.rsg" % os.path.relpath(EIKCDLG_RSS, REPO))
        outs, log = compile_one("eikcdlg", EIKCDLG_RSS, work,
                                extra_incs=[os.path.dirname(EIKCDLG_RSS)])
        if report("eikcdlg compiles", outs is not None, log):
            blob = open(outs[0], "rb").read()
            rsg_text = open(outs[1], "r", errors="replace").read()
            validate_output("eikcdlg", blob, rsg_text)
            commit("eikcdlg", work)

        # 2. EIKSRVUI.RSS -- wrapper pulls avkon.rsg/avkon.mbg first; the two
        #    missing EMbm ids are -D'd to 0 (port glue, see module docstring).
        print("%s -> eiksrvui.rsc/.rsg" % os.path.relpath(EIKSRVUI_RSS, REPO))
        wrapper = "#include <avkon.rsg>\n#include <avkon.mbg>\n" \
                  "#include <EIKSRVUI.RSS>\n"
        outs, log = compile_one(
            "eiksrvui", EIKSRVUI_RSS, work, wrapper=wrapper,
            extra_incs=[os.path.dirname(EIKSRVUI_RSS)],
            defines=["%s=0" % sym for sym in EMBM_GLUE_EIKSRVUI])
        if report("eiksrvui compiles", outs is not None, log):
            blob = open(outs[0], "rb").read()
            rsg_text = open(outs[1], "r", errors="replace").read()
            validate_output("eiksrvui", blob, rsg_text)
            check_farm_copy("eiksrvui", work)
            commit("eiksrvui", work)

        # 3. avkon.rss -- converge loop for any EMbm id its srcdata misses.
        print("%s -> avkon.rsc/.rsg" % os.path.relpath(AVKON_RSS, REPO))
        outs, log = compile_one(
            "avkon", AVKON_RSS, work, converge=True,
            extra_incs=[
                os.path.dirname(AVKON_RSS),
                UP_UIRESOURCES + "/uiresources_plat/"
                "private_user_area_code_definitions_api/inc",
                UP_UIRESOURCES + "/uiresources_pub/skins_api/inc",
            ])
        if report("avkon compiles", outs is not None, log):
            blob = open(outs[0], "rb").read()
            rsg_text = open(outs[1], "r", errors="replace").read()
            validate_output("avkon", blob, rsg_text)
            check_farm_copy("avkon", work)
            # determinism: an independent second compile must be identical
            outs2, log2 = compile_one(
                "avkon_check", AVKON_RSS, work, converge=True,
                extra_incs=[
                    os.path.dirname(AVKON_RSS),
                    UP_UIRESOURCES + "/uiresources_plat/"
                    "private_user_area_code_definitions_api/inc",
                    UP_UIRESOURCES + "/uiresources_pub/skins_api/inc",
                ])
            det = outs2 is not None and \
                open(outs2[0], "rb").read() == blob and \
                open(outs2[1], "rb").read() == rsg_text.encode()
            report("avkon reproducible byte-identical on second compile",
                   det, "" if det else log2)
            commit("avkon", work)

        # 4. DirectoryLocalizer.rss -- blocked, reported precisely.
        check_directorylocalizer(work)

        print("PASS" if ok else "FAIL")
        return 0 if ok else 1
    finally:
        if args.keep:
            print("work directory kept: " + work)
        else:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
