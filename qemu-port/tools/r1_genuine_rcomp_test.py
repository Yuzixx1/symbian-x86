#!/usr/bin/env python3
"""r1_genuine_rcomp_test.py -- host build of the GENUINE RCOMP resource compiler.

Builds host-tools/rcomp from the verbatim upstream sources in
upstream-symbian/oss.FCL.interim.SFTools.LinuxBuild/bintools/rcomp (plus the
five documented port shims: the pre-standard <iostream.h>/<fstream.h>
wrappers, the LP64 Mark cookie in RCBINSTR, the LINKARRA String*/unistd fixes
and the fork/exec call to the uidcrc companion), then proves the result really
is RCOMP by recompiling upstream .rss fixtures and byte-comparing the output
against the goldens that ship in the same tree:

  tsrc/TUTEXT.RSS -> tsrc/TUTEXT16.RSC + tsrc/TUTEXT0.RSG   (`rcomp -u`)
  tsrc/TWTEXT.RSS -> tsrc/TWTEXT16.RSC + tsrc/TWTEXT0.RSG   (`rcomp -u`)

Also checks the genuine 16-byte checked-UID header (uid1 0x101f4a6b, the
source UID2, uid3 derived from the resource NAME, CCITT checksum over
alternate bytes), the five deprecated-character diagnostics, and the
syntax-error paths of tsrc/ERROR1.RSS from tsrc/TEST.CMD.

No QEMU, no kernel, no writes outside the work directory; the upstream tree is
only read.

Usage: python3 tools/r1_genuine_rcomp_test.py [--no-build] [--keep]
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

UPSTREAM = (REPO + "/upstream-symbian/oss.FCL.interim.SFTools.LinuxBuild"
            "/bintools/rcomp")
IMGLIB = (REPO + "/upstream-symbian/oss.FCL.interim.SFTools.LinuxBuild"
          "/imgtools/imglib")
HOST = PORT + "/host-tools/rcomp"
BUILD = HOST + "/build"
RCOMP = BUILD + "/rcomp"
UIDCRC = BUILD + "/uidcrc"

# The only files that may differ from upstream, and why.
SHIMMED = {
    "inc/RCBINSTR.H": "LP64 pointer-sized Mark::iOtherData cookie",
    "src/RCBINSTR.CPP": "casts into that cookie",
    "src/LINKARRA.CPP": "ErrorHandler::Register takes const String*",
    "src/localise.cpp": "<unistd.h> for mkstemp/close",
    "src/main.cpp": "SetBase on Linux, fork/exec uidcrc instead of system()",
}

UID1 = 0x101F4A6B
UID2 = 0x75632096  # UID2 in tsrc/TUTEXT.RSS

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


def check_sources():
    """Every copied source must be byte-identical to upstream except SHIMMED."""
    print("genuine source provenance")
    bad = []
    checked = 0
    for sub in ("src", "inc"):
        upsub, mysub = UPSTREAM + "/" + sub, HOST + "/" + sub
        for name in sorted(os.listdir(upsub)):
            upath = os.path.join(upsub, name)
            if not os.path.isfile(upath):
                continue
            mpath = os.path.join(mysub, name)
            if not os.path.exists(mpath):
                bad.append("%s/%s missing" % (sub, name))
                continue
            same = open(upath, "rb").read() == open(mpath, "rb").read()
            want_same = ("%s/%s" % (sub, name)) not in SHIMMED
            checked += 1
            if same != want_same:
                bad.append("%s/%s %s" % (sub, name,
                                         "unexpectedly modified" if want_same
                                         else "shim not applied"))
    pairs = [("uidcrc/genuine/uidcrc.cpp", IMGLIB + "/e32uid/uidcrc.cpp"),
             ("uidcrc/genuine/e32uid.cpp", IMGLIB + "/e32uid/e32uid.cpp"),
             ("uidcrc/genuine/uidcrc.mmp", IMGLIB + "/group/uidcrc.mmp")]
    for mine, up in pairs:
        if open(HOST + "/" + mine, "rb").read() != open(up, "rb").read():
            bad.append(mine + " differs from " + up)
        checked += 1
    report("verbatim copies (%d files, %d documented shims)" % (checked, len(SHIMMED)),
           not bad, "; ".join(bad[:3]))
    return not bad


def build(do_build):
    print("host build")
    if do_build:
        r = run(["make", "-j4"], cwd=HOST)
        if r.returncode:
            report("make", False, r.stdout.strip().splitlines()[-1:])
            return False
    for tool in (RCOMP, UIDCRC):
        if not (os.path.isfile(tool) and os.access(tool, os.X_OK)):
            report(os.path.basename(tool) + " built", False, "missing " + tool)
            return False
    report("rcomp + uidcrc built", True,
           "%d bytes" % os.path.getsize(RCOMP))
    return True


def check_uidcrc(work):
    """The genuine e32uid.cpp checksum must agree with the port's own copy."""
    print("uidcrc companion (genuine e32uid.cpp)")
    triples = [(UID1, UID2, 0x00063FAA), (UID1, 0x10000000, 0x00000000),
               (0, 0, 0), (0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF)]
    good = True
    for uid1, uid2, uid3 in triples:
        out = os.path.join(work, "uidcrc_%08x.bin" % uid3)
        r = run([UIDCRC, hex(uid1), hex(uid2), hex(uid3), out])
        if r.returncode != 0:
            good = False
            break
        want = struct.pack("<4I", uid1, uid2, uid3,
                           uid_checksum(uid1, uid2, uid3))
        if open(out, "rb").read() != want:
            good = False
            break
    report("%d checked-UID headers match mke32.uid_checksum" % len(triples), good)
    return good


def compile_rss(work, rss):
    """Run the host rcomp the way tsrc/TEST.CMD does for the -u fixtures."""
    stem = rss[:-4]
    rsc, rsg = stem + ".RSC.NEW", stem + ".RSG.NEW"
    r = run([RCOMP, "-u", "-s" + rss, "-o" + rsc, "-h" + rsg], cwd=work)
    return r, os.path.join(work, rsc), os.path.join(work, rsg)


def check_fixture(work, rss, golden_rsc, golden_rsg, label):
    print("%s fixture (%s)" % (label, rss))
    r, rsc, rsg = compile_rss(work, rss)
    if not report("rcomp exit 0", r.returncode == 0,
                  " / ".join(r.stdout.strip().splitlines()[:2])):
        return False
    for path, golden in ((rsc, golden_rsc), (rsg, golden_rsg)):
        got, want = open(path, "rb").read(), open(golden, "rb").read()
        report("%s == genuine %s (%d bytes)"
               % (os.path.basename(path), os.path.basename(golden), len(want)),
               got == want,
               "" if got == want else "first diff at %d"
               % next((i for i, (a, b) in enumerate(zip(got, want)) if a != b),
                      min(len(got), len(want))))
    # The golden .rsc header is authoritative for uid2/uid3 (uid3 is derived from
    # the NAME in the source); what is worth re-deriving is the checksum rule.
    blob = open(rsc, "rb").read()
    uids = struct.unpack_from("<4I", blob, 0)
    golden_uids = struct.unpack_from("<4I", open(golden_rsc, "rb").read(), 0)
    report("checksum is CCITT over alternate UID bytes",
           uids == golden_uids
           and uids[3] == uid_checksum(uids[0], uids[1], uids[2]),
           "%08x %08x %08x %08x" % uids)
    report("uid1 is the resource-file UID and the offset flag is set",
           uids[0] == UID1 and blob[16] & 0x01 == 0x01,
           "flags=0x%02x" % blob[16])
    return True


def check_markers(work):
    """Resource ids are allocated from the NAME, so the .rsg carries the marker."""
    print("genuine compilation markers")
    rsg = open(os.path.join(work, "TUTEXT.RSG.NEW"), "r", errors="replace").read()
    for label in ("LIST_1", "BEGIN_EXCEPT", "UNBROKEN_STRING"):
        report("#define " + label + " emitted", label in rsg)
    rsc = open(os.path.join(work, "TUTEXT.RSC.NEW"), "rb").read()
    report("source text compiled into .rsc", b"item 1" in rsc and b"item 2" in rsc)


def check_diagnostics(work):
    """tsrc/TEST.CMD: 'Expect five problem messages about deprecated characters'."""
    print("deprecated-character diagnostics")
    r, _, _ = compile_rss(work, "TUTEXT.RSS")
    lines = [ln for ln in r.stdout.splitlines()
             if "Deprecated non-unicode value" in ln]
    want = [124, 125, 129, 137, 144]
    got = sorted(int(ln.split("(")[1].split(")")[0]) for ln in lines)
    report("five warnings on the genuine source lines", got == want, str(got))


def check_error_paths(work):
    """tsrc/TEST.CMD test 2: ERROR1.RSS under each tsrc/TEST2.DAT define."""
    print("error paths (tsrc/ERROR1.RSS)")
    cpp = shutil.which("cpp")
    if not cpp:
        print("  [SKIP] no cpp on PATH")
        return
    cases = {"STUPID": ("Unrecognised character set name", 0),
             "H_SYNTAX_ERROR_1": ("syntax error", 1),
             "MAIN_SYNTAX_ERROR_1": ("syntax error", 1)}
    for macro, (needle, want_rc) in sorted(cases.items()):
        # TEST.CMD pipes cpp output into rcomp; the port takes the same text
        # from a regular file because RCOMP probes a BOM and fsetpos()s back,
        # which a pipe cannot do.
        pre = run([cpp, "-I", ".", "-D" + macro], cwd=work,
                  stdin=open(os.path.join(work, "ERROR1.RSS"), "rb"))
        if pre.returncode:
            report("cpp -D" + macro, False, pre.stdout.strip()[:120])
            continue
        src = os.path.join(work, macro + ".i")
        open(src, "w").write(pre.stdout)
        out = os.path.join(work, "E_" + macro + ".RSC")
        r = subprocess.run([RCOMP, "-u", "-o" + out, "-h" + out[:-4] + ".RSG"],
                           cwd=work, env=host_env(), stdin=open(src, "rb"),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True)
        report("%s -> %r, exit %d" % (macro, needle, want_rc),
               needle in r.stdout and r.returncode == want_rc,
               " / ".join(r.stdout.strip().splitlines()[:2]) or "<no output>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    work = tempfile.mkdtemp(prefix="r1_rcomp_")
    try:
        check_sources()
        if build(not args.no_build):
            check_uidcrc(work)
            for name in ("TUTEXT.RSS", "TWTEXT.RSS", "ERROR1.RSS", "ERROR1.RH"):
                shutil.copy(os.path.join(UPSTREAM, "tsrc", name), work)
            # tsrc/ERROR1.RSS includes error1.rh in lower case
            shutil.copy(os.path.join(UPSTREAM, "tsrc", "ERROR1.RH"),
                        os.path.join(work, "error1.rh"))
            if check_fixture(work, "TUTEXT.RSS",
                             os.path.join(UPSTREAM, "tsrc", "TUTEXT16.RSC"),
                             os.path.join(UPSTREAM, "tsrc", "TUTEXT0.RSG"),
                             "TUTEXT (16-bit)"):
                check_markers(work)
            check_fixture(work, "TWTEXT.RSS",
                          os.path.join(UPSTREAM, "tsrc", "TWTEXT16.RSC"),
                          os.path.join(UPSTREAM, "tsrc", "TWTEXT0.RSG"),
                          "TWTEXT (16-bit only)")
            check_diagnostics(work)
            check_error_paths(work)
    finally:
        if args.keep:
            print("work directory kept: " + work)
        else:
            shutil.rmtree(work, ignore_errors=True)

    print("[%s] r1_genuine_rcomp_test" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
