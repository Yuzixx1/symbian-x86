#!/usr/bin/env python3
"""build_bctestpane.py -- build BCTESTPANE.E32, the smallest genuine AvKon app.

The app is the S60 5th edition BCTestPane app/appui/document/view/container
shape from

    upstream-symbian/oss.FCL.sf.mw.classicui/classicui_plat/tsrc/bc/apps/
        S60_SDK5.0/bctestpane          (group/bctestpane.mmp, .rss, src/, inc/)

with the BC test framework half (CBCTestUtil, bctestpanecase.cpp) left out:
that half only drives the pane cases, and bctestutil.lib is not a genuine
image in this tree.  What the app does is the genuine S60 app contract --

    E32Main -> EikStart::RunApplication(NewApplication)
    CBCTestPaneApp      : CAknApplication
    CBCTestPaneDocument : CEikDocument
    CBCTestPaneAppUi    : CAknViewAppUi  (status pane + softkeys)
    CBCTestPaneView     : CAknView
    CBCTestPaneContainer: CCoeControl    (draws the app area)

-- so the status-pane and softkey chrome is built by the resident genuine
AVKON.DLL / EIKCORE.DLL / EIKCTL.DLL / CONE.DLL code from the app's own
resource file, not by this script.

Build pipeline (the same one genuine/guifixture/build_guifixture.py and
tools/genuine_build.py use):

  1. rcomp the group/bctestpane.rss (via `gcc -E` first -- rcomp has no
     preprocessor) into obj/bctestpane.rsg + obj/bctestpane.rsc.
  2. compile every src/*.cpp with the port's proven genuine flags, the AvKon
     casefold include roots and the force-included prefix header.
  3. link pass 1 with --unresolved-symbols=ignore-all, collect `nm -u`, and
     resolve every undefined symbol against the genuine EABI defs below.
     A symbol absent from every def fails the build -- there are no link
     stubs here, so no unavailable path is silently swallowed (fail closed).
  4. one call thunk per import (jmp through the PE2 IAT slot), link pass 2 to
     measure the true .text end, place the IAT, final link.
  5. pack with genuine/pack_multi.py (one import block per provider, genuine
     ordinals) and validate with tools/e32read.py.

Reads only: kernelhwsrv/ and upstream-symbian/ are never written.  Every
output stays inside genuine/bctestpane/.  Nothing is staged: no boot list, no
manifest, no variant file names this image.

Usage (from qemu-port/):
  python3 genuine/bctestpane/build_bctestpane.py
  python3 genuine/bctestpane/build_bctestpane.py --keep-going   (diagnostics)
"""
import argparse
import json
import os
import re
import shlex
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parents[1]
REPO = PORT.parent
EKA = REPO / "kernelhwsrv" / "kernel" / "eka"
KH = REPO / "kernelhwsrv"
UP = REPO / "upstream-symbian"
CLASSICUI = UP / "oss.FCL.sf.mw.classicui"
GRAPHICS = UP / "oss.FCL.sf.os.graphics"
APPSUPPORT = UP / "oss.FCL.sf.mw.appsupport"
OSSRV = UP / "oss.FCL.sf.os.ossrv"

OBJ = HERE / "obj"
OUT = HERE / "BCTESTPANE.E32"
RCOMP = PORT / "host-tools" / "rcomp" / "build" / "rcomp"

sys.path.insert(0, str(PORT / "tools"))
import genuine_build as gb  # noqa: E402  (the proven genuine flag/define set)

# S60_SDK5.0/bctestpane/group/bctestpane.mmp: UID 0x0 0x2000475A.
APP_UID3 = 0x2000475A

SOURCES = [
    HERE / "src" / "bctestpaneapp.cpp",
    HERE / "src" / "bctestpanedocument.cpp",
    HERE / "src" / "bctestpaneappui.cpp",
    HERE / "src" / "bctestpaneview.cpp",
    HERE / "src" / "bctestpanecontainer.cpp",
]

# The app's resource blocks (MMP START RESOURCE), built into obj/ only.
RSS_MAIN = HERE / "group" / "bctestpane.rss"
RSS_REG = HERE / "group" / "bctestpane_reg.rss"

# (provider key, genuine EABI def) -- resolution order.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("ws32", GRAPHICS / "windowing" / "windowserver" / "eabi" / "WS322U.DEF"),
    ("fbscli", GRAPHICS / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF"),
    ("bitgdi", GRAPHICS / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF"),
    ("gdi", GRAPHICS / "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("apparc", APPSUPPORT / "appfw" / "apparchitecture" / "eabi" / "APPARCU.DEF"),
    ("apfile", APPSUPPORT / "appfw" / "apparchitecture" / "eabi" / "apfile_legacyu.def"),
    ("apgrfx", APPSUPPORT / "appfw" / "apparchitecture" / "eabi" / "apgrfx_legacyu.def"),
    ("bafl", OSSRV / "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
    ("ecom", OSSRV / "lowlevellibsandfws" / "pluginfw" / "Framework" / "eabi" / "EComu.def"),
    ("cone", CLASSICUI / "lafagnosticuifoundation" / "cone" / "eabi" / "CONEU.DEF"),
    ("eikcore", CLASSICUI / "commonuisupport" / "uikon" / "eabi" / "EIKCOREU.DEF"),
    ("eiksrv", CLASSICUI / "commonuisupport" / "uikon" / "eabi" / "EIKSRVU.DEF"),
    ("eiksrvc", CLASSICUI / "commonuisupport" / "uikon" / "eabi" / "EIKSRVCU.DEF"),
    ("eikctl", CLASSICUI / "uifw" / "eikctl" / "EABI" / "EIKCTLU.DEF"),
    ("eikcoctl", CLASSICUI / "uifw" / "EikStd" / "EABI" / "EIKCOCTLU.DEF"),
    ("avkon", CLASSICUI / "uifw" / "AvKon" / "EABI" / "AVKONU.def"),
]

DEFS = list(gb.GENUINE_DEFINES)               # tools/genuine_build.py's set
FLAGS = list(gb.COMPILE_FLAGS) + [            # ... and its proven x86 flags
    "-nostdlib",
    # genuine TUid brace init; genuine "extra qualification" spellings
    "-Wno-narrowing", "-fpermissive"]

INCS = [
    # the generated resource-id header for this app (obj/bctestpane.rsg)
    OBJ,
    # this app's own headers
    HERE / "inc",
    # prepared case-folded include roots the uikon/avkon/gdi chunks maintain
    PORT / "genuine" / "avkon" / "inc",
    PORT / "genuine" / "avkon" / "imports",
    PORT / "genuine" / "avkon" / "imports" / "inc",
    PORT / "genuine" / "uikon" / "inc",
    PORT / "genuine" / "uikon" / "imports" / "inc",
    PORT / "genuine" / "gdi" / "inc",
    PORT / "genuine" / "gdi" / "imports" / "inc",
    PORT / "genuine" / "appfw" / "imports" / "inc",
    # base + absent-library declarations
    EKA / "include",
    KH / "userlibandfileserver" / "fileserver" / "inc",
    KH / "userlibandfileserver" / "domainmgr" / "inc",
    PORT / "build" / "export",
    PORT / "inc",
    PORT / "variant",
]

FLAGS = ["-m32", "-march=i486", "-Os", "-ffreestanding", "-nostdlib",
         "-fno-pic", "-fno-pie", "-fno-builtin", "-fno-stack-protector",
         "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics",
         "-mpreferred-stack-boundary=2", "-fno-common",
         "-freg-struct-return", "-fshort-wchar",
         # genuine TUid brace init; genuine "extra qualification" spellings
         "-Wno-narrowing", "-fpermissive", "-w"]

CODE_BASE = 0x400000
IAT_ALIGN = 16


def run(*args, **kw):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)   # harness libstdc++ breaks host cc1plus
    echo = kw.pop("echo", True)
    if echo:
        print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    return subprocess.run([str(a) for a in args], **kw, env=env)


def build_resources():
    """rcomp the app's .rss blocks into obj/ (genuine host rcomp)."""
    if not RCOMP.exists():
        raise SystemExit(f"rcomp missing: {RCOMP} (build it with "
                         f"tools/r1_genuine_rcomp_test.py first)")
    rss_incs = [f"-I{p}" for p in INCS if Path(p).is_dir()]
    made = {}
    # main first: the registration .rss includes <bctestpane.rsg>
    for rss, stem in ((RSS_MAIN, "bctestpane"), (RSS_REG, "bctestpane_reg")):
        pp = OBJ / f"{stem}_pp.rss"
        rsc = OBJ / f"{stem}.rsc"
        rsg = OBJ / f"{stem}.rsg"
        r = run("gcc", "-E", "-x", "c", "-P", *rss_incs, rss, "-o", pp)
        if r.returncode:
            raise SystemExit(f"cpp pre-pass failed for {rss}")
        # rcomp otherwise derives UID3 from NAME BCTP (0x0000a47d), which
        # CCoeEnv::AddResourceFileL's ConfirmSignatureL rejects against the
        # app UID 0x2000475A.  Pass the genuine app UID as rcomp's uid triple;
        # uidcrc then writes the checked UID header itself.  The registration
        # resource keeps its own UID3 from the .rss.
        uid_arg = "-{0,0x2000475A}" if stem == "bctestpane" else "-u"
        r = run(RCOMP, uid_arg, f"-s{pp}", f"-o{rsc}", f"-h{rsg}")
        if r.returncode:
            raise SystemExit(f"rcomp failed for {rss}")
        made[stem] = (rsc, rsg)
        print(f"resources: {rss.name} -> {rsc.name} ({rsc.stat().st_size} bytes), "
              f"{rsg.name}", flush=True)
    return made


def parse_def(path):
    """name -> 1-based ordinal from a genuine EABI def file."""
    table = {}
    for ln in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(\S+)\s+@\s*(\d+)", ln)
        if m:
            table[m.group(1)] = int(m.group(2))
    return table


def trapped_exports():
    """image stem -> {symbol names} the chunk filled with a missing-export trap.

    Every genuine chunk build records the export slots it could not implement
    in <chunk>/obj/<image>_traps.json (a `push <ordinal>; jmp
    E32MissingExportTrap` stub).  Importing one of those slots would load fine
    and panic on first call, so the build refuses them.
    """
    table = {}
    for path in sorted((PORT / "genuine").glob("*/obj/*_traps.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        names = {t["name"] for t in data.get("trapped", []) if "name" in t}
        if names:
            image = path.name[: -len("_traps.json")]
            table.setdefault(image, set()).update(names)
    return table


def provider_image(key):
    """The resident image that will serve a provider block at load time."""
    if key == "euser":
        return REPO / "EUSER.DLL"          # prebuilt genuine EUSER (never rebuilt)
    return PORT / "genuine" / "build" / f"{key.upper()}.DLL"


def export_slot_is_trap(image, ordinal):
    """True when the image's export ordinal holds the missing-export trap.

    The chunk builds fill an unimplementable export slot with
    `push <ordinal>; jmp E32MissingExportTrap`, so the export directory entry
    for such an ordinal points at exactly that 10-byte sequence.  This is the
    authoritative check: it reads the packed image, not the build bookkeeping.
    Returns None when the image layout cannot be read (e.g. a genuine prebuilt
    image that predates this packer).
    """
    blob = image.read_bytes()
    try:
        exp_off, exp_n = struct.unpack_from("<Ii", blob, 88)
        code_off, = struct.unpack_from("<I", blob, 100)
    except struct.error:
        return None
    if not exp_off or not 0 < ordinal <= exp_n or exp_off + 4 * ordinal > len(blob):
        return None
    tgt, = struct.unpack_from("<i", blob, exp_off + 4 * (ordinal - 1))
    at = code_off + tgt
    head = blob[at:at + 10]
    if len(head) != 10:
        return None
    return (head[0] == 0x68 and head[5] == 0xE9
            and struct.unpack_from("<I", head, 1)[0] == ordinal)


def text_end(elf):
    blob = elf.read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


# The chrome this fixture exists for, as concrete import slots: if a refactor
# stops calling the status pane or the softkey container, the build fails
# instead of shipping an app that draws nothing.  (SwitchLayoutL and the
# CWindowGc drawing are virtual: they reach the genuine implementations through
# the vtable of the objects the provider images construct, so they have no IAT
# slot and cannot be asserted here.)
REQUIRED_CHROME = [
    ("eikcore", "_ZN8EikStart14RunApplicationE22TApaApplicationFactory",
     "E32Main -> EikStart::RunApplication"),
    ("avkon", "_ZN13CAknViewAppUi14BaseConstructLEi", "CAknViewAppUi::BaseConstructL"),
    ("avkon", "_ZN9CAknAppUi10StatusPaneEv", "CAknAppUi::StatusPane"),
    (("eikcoctl", "eikcore"), "_ZNK18CEikStatusPaneBase8ControlLE4TUid",
     "CEikStatusPaneBase::ControlL (title pane)"),
    ("avkon", "_ZN13CAknTitlePane8SetTextLERK7TDesC16", "CAknTitlePane::SetTextL"),
    ("eikcoctl", "_ZN24CEikButtonGroupContainer14SetCommandSetLEi",
     "CEikButtonGroupContainer::SetCommandSetL (softkeys)"),
    ("avkon", "_ZN8CAknView14BaseConstructLEi", "CAknView::BaseConstructL"),
    ("avkon", "_ZN13CAknViewAppUi8AddViewLEP8CAknView", "CAknViewAppUi::AddViewL"),
    ("avkon", "_ZN13CAknViewAppUi18ActivateLocalViewLE4TUid",
     "CAknViewAppUi::ActivateLocalViewL"),
    ("cone", "_ZN11CCoeControl13CreateWindowLEv", "CCoeControl::CreateWindowL"),
]


def check_chrome(imports):
    """Fail closed when a status-pane/softkey call site disappears."""
    have = {(provider, sym) for sym, provider, _ in imports}
    missing = [(p, s, what) for p, s, what in REQUIRED_CHROME
               if not any((provider, s) in have
                          for provider in ((p,) if isinstance(p, str) else p))]
    if missing:
        raise SystemExit("fail closed: the chrome this fixture exists for is "
                         "gone from the import list: "
                         + ", ".join(f"{what} ({p})" for p, _, what in missing))
    print(f"chrome: {len(REQUIRED_CHROME)} status-pane/softkey/app-furniture "
          f"call sites bound to genuine exports", flush=True)


def selftest():
    """Prove the trap verifier has teeth before trusting a green build.

    Known-trapped avkon slots (genuine/avkon/obj/avkon_traps.json) must read
    back as traps; slots this app imports must read back as real code.
    """
    print("== build_bctestpane.py trap-verifier self-check ==")
    cases = [
        ("avkon", 3871, True,  "_ZThn4_N14CAknItemFinder13ParseThisTextE..."),
        ("avkon", 3872, True,  "_ZThn4_N14CAknItemFinder14CreateDoItTextE..."),
        ("avkon", 360, False, "CAknTitlePane::SetTextL"),
        ("eikcoctl", 880, False, "CEikButtonGroupContainer::SetCommandSetL"),
        ("eikcoctl", 1376, False, "CEikStatusPaneBase::ControlL"),
    ]
    trapped = trapped_exports()
    failures = 0
    for key, ordinal, expect_trap, what in cases:
        image = provider_image(key)
        got = export_slot_is_trap(image, ordinal)
        listed = None
        table = trapped.get(key)
        if table is not None:
            # the chunk's own bookkeeping, cross-checked against the image
            listed = any(t.get("ordinal") == ordinal
                         for f in (PORT / "genuine").glob(f"*/obj/{key}_traps.json")
                         for t in json.loads(f.read_text()).get("trapped", []))
        ok = got is expect_trap and (listed is None or listed is expect_trap)
        print(f"  {'OK  ' if ok else 'FAIL'} {key}:{ordinal} "
              f"{'trap' if got else 'real code'} (expected "
              f"{'trap' if expect_trap else 'real code'}) {what}"
              f"{'' if listed is None else f' [chunk table says trapped={listed}]'}")
        failures += 0 if ok else 1
    if failures:
        raise SystemExit(f"selftest: {failures} failure(s)")
    print("selftest: PASS (traps detected, real slots accepted)")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep-going", action="store_true",
                    help="report the import picture even if the provider "
                         "block/slot caps or defs are not satisfied")
    ap.add_argument("--selftest", action="store_true",
                    help="run the trap-verifier self-check and exit")
    args = ap.parse_args()

    if args.selftest:
        selftest()
        return

    OBJ.mkdir(parents=True, exist_ok=True)
    build_resources()

    objs = []
    for i, src in enumerate(SOURCES):
        dst = OBJ / f"{src.stem}.o"
        cmd = ["g++"] + FLAGS
        cmd += [f"-D{d}" for d in DEFS] + [f"-I{p}" for p in INCS]
        cmd += ["-include", str(HERE / "imports" / "bctestpane_prefix.h")]
        cmd += ["-x", "c++", "-c", str(src), "-o", str(dst)]
        if run(*cmd, echo=False).returncode:
            raise SystemExit(f"compile failed: {src}")
        print(f"compiled {src.name}", flush=True)
        objs.append(dst)

    start_obj = OBJ / "start.o"
    if run("gcc", "-m32", "-c", str(PORT / "user" / "start.S"),
           "-o", str(start_obj), echo=False).returncode:
        raise SystemExit("start.S compile failed")

    link_script = HERE / "link_bctestpane.ld"
    pass1 = OBJ / "bctestpane_pass1.elf"
    if run("ld", "-m", "elf_i386", "--emit-relocs", "-T", str(link_script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1),
           str(start_obj), *map(str, objs), libgcc(), echo=False).returncode:
        raise SystemExit("pass1 link failed")

    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"genuine def missing for provider {key}: {deff}")
        tables.append((key, parse_def(deff)))

    nm = run("nm", "-u", str(pass1), capture_output=True, text=True, echo=False)
    undef = sorted({ln.split()[-1] for ln in nm.stdout.splitlines() if ln.strip()})
    # No import may land on an export slot the provider chunk could not
    # implement: those slots hold `push <ordinal>; jmp E32MissingExportTrap`
    # stubs, which load fine and panic on first call.  A def can name a slot a
    # chunk later trapped (the UIKON layer's EIKCOREU.DEF still lists the
    # EikCtl-owned CEikStatusPaneBase members EIKCORE itself does not
    # implement), so a trapped slot is skipped and the next def that has the
    # symbol and really implements it wins.
    traps = trapped_exports()
    imports, unknown, moved = [], [], []
    for sym in undef:
        for key, table in tables:
            if sym not in table:
                continue
            if sym in traps.get(key, ()):
                moved.append((sym, key))
                continue
            imports.append((sym, key, table[sym]))
            break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (next(k for k, _ in tables if k == i[1]), i[0]))
    providers = sorted({p for _, p, _ in imports})
    print(f"imports={len(imports)} from {len(providers)} provider(s) "
          f"{providers} unknown={len(unknown)}", flush=True)
    for sym, key in moved:
        print(f"    skipped trapped {key}:{sym}", flush=True)
    for key, _ in tables:
        n = sum(1 for _, p, _ in imports if p == key)
        if n:
            print(f"    {key}: {n}", flush=True)
            print(f"        def {dict(PROVIDER_DEFS)[key]}", flush=True)
    if unknown:
        msg = ("fail closed: unresolved symbols absent from every genuine def "
               "(or only present as trapped slots): "
               + ", ".join(unknown[:12]))
        if not args.keep_going:
            raise SystemExit(msg)
        print("WARNING: " + msg, flush=True)

    for key in providers:
        image = provider_image(key)
        if key == "euser":
            print(f"    bind {key:<9} <- {image}  (prebuilt genuine EUSER; "
                  f"never rebuilt, so no trap table)", flush=True)
        else:
            print(f"    bind {key:<9} <- {image}", flush=True)

    # Authoritative slot check: every ordinal this image will load must point
    # at real code in the provider image, never at a missing-export trap.
    checked = trapped_images = 0
    for sym, key, ordinal in imports:
        if key == "euser":
            continue          # genuine prebuilt EUSER: no chunk, no traps
        verdict = export_slot_is_trap(provider_image(key), ordinal)
        if verdict is None:
            continue
        checked += 1
        if verdict:
            trapped_images += 1
            print(f"    TRAP slot {key}:{ordinal} {sym}", flush=True)
    if trapped_images:
        raise SystemExit(f"fail closed: {trapped_images} import slot(s) point "
                         f"at missing-export traps in the resident images")
    print(f"    verified {checked} export slot(s) are real code "
          f"(0 traps)", flush=True)

    from elf2e32 import K_MAX_IMPORT_DLLS, K_MAX_IMPORT_SLOTS
    if len(providers) > K_MAX_IMPORT_DLLS or len(imports) > K_MAX_IMPORT_SLOTS:
        msg = (f"fail closed: {len(providers)} provider blocks / {len(imports)} "
               f"slots exceed the loader caps "
               f"(KE32MaxImportDlls={K_MAX_IMPORT_DLLS}, "
               f"KE32MaxImportSlots={K_MAX_IMPORT_SLOTS})")
        if not args.keep_going:
            raise SystemExit(msg)
        print("WARNING: " + msg, flush=True)

    if args.keep_going and (unknown or len(providers) > K_MAX_IMPORT_DLLS):
        return

    check_chrome(imports)

    # One call thunk per import: genuine code calls the thunk (R_386_PC32);
    # the thunk jumps through the PE2 IAT slot, which the loader overwrites
    # with the provider's genuine export address.
    thunks = OBJ / "bctestpane_thunks.S"
    with thunks.open("w") as f:
        f.write("/* Generated by genuine/bctestpane/build_bctestpane.py: "
                "PE2 import thunks. */\n.section .text\n")
        for sym, _, _ in imports:
            f.write(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
        f.write('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = OBJ / "bctestpane_thunks.o"
    if run("gcc", "-m32", "-c", str(thunks), "-o", str(thunk_obj),
           echo=False).returncode:
        raise SystemExit("thunk asm failed")

    pass2 = OBJ / "bctestpane_pass2.elf"
    if run("ld", "-m", "elf_i386", "--emit-relocs", "-T", str(link_script),
           "--unresolved-symbols=ignore-all", "-o", str(pass2),
           str(start_obj), *map(str, objs), str(thunk_obj), libgcc(),
           echo=False).returncode:
        raise SystemExit("pass2 link failed")
    iat_start = (text_end(pass2) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"pass2 text end {text_end(pass2):#x} -> IAT at {iat_start:#x}",
          flush=True)

    final = OBJ / "bctestpane.elf"
    link2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(link_script),
             "-o", str(final)]
    for k, (sym, _, _) in enumerate(imports):
        link2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    link2 += [str(start_obj), *map(str, objs), str(thunk_obj), libgcc()]
    if run(*link2, echo=False).returncode:
        raise SystemExit("final link failed")

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    spec = ";".join(f"{key}:{','.join(str(o) for o in ords)}"
                    for key, ords in blocks)
    if run("python3", PORT / "genuine" / "pack_multi.py", str(final), str(OUT),
           "--iat-start", hex(iat_start), "--uid3", hex(APP_UID3),
           "--imports", spec,
           # Genuine MMP sets EPOCSTACKSIZE 0x10000; match it here.
           "--stack-size", "0x10000").returncode:
        raise SystemExit("pack failed")
    if run("python3", PORT / "tools" / "e32read.py", str(OUT)).returncode:
        raise SystemExit("E32 validation failed")

    with (HERE / "bctestpane_imports.txt").open("w") as f:
        f.write("# provider ordinal symbol (IAT slot order)\n")
        for sym, provider, ordinal in imports:
            f.write(f"{provider} {ordinal} {sym}\n")
    print(f"RESULT: {OUT} ({OUT.stat().st_size} bytes, {len(imports)} imports "
          f"from {len(blocks)} provider(s))")


if __name__ == "__main__":
    main()
