#!/usr/bin/env python3
"""build_guifixture.py -- build the GUIFIXTURE first-window fixture as a PE2 E32.

Compiles genuine/guifixture/guifixture_app.cpp (the app/appui template-shaped
fixture, see its header comment and README) with the port's proven genuine
compile flags, links it in two passes (pass1 with --unresolved-symbols=
ignore-all, nm -u to collect imports, one call thunk per import), and packs
with genuine/pack_multi.py using per-provider blocks whose ordinals come from
the genuine EABI defs:

    euser   kernelhwsrv/kernel/eka/bx86gcc/euseru.def
    ws32    oss.FCL.sf.os.graphics/windowing/windowserver/eabi/WS322U.DEF
    fbscli  oss.FCL.sf.os.graphics/fbs/fontandbitmapserver/eabi/FBSCLI2U.DEF
    bitgdi  oss.FCL.sf.os.graphics/graphicsdeviceinterface/bitgdi/eabi/BITGDI2U.DEF
    apparc  oss.FCL.sf.mw.appsupport/appfw/apparchitecture/eabi/APPARCU.DEF

Every undefined symbol must resolve against one of those defs or the build
fails -- there are no link stubs in this image, so no unavailable path can be
silently swallowed (fail closed).  kernelhwsrv/ and upstream-symbian/ are only
read.  All output stays inside genuine/guifixture/.

Usage: python3 genuine/guifixture/build_guifixture.py
Output: genuine/guifixture/GUIFIXTURE.E32 (+ obj/ intermediates,
guifixture_imports.txt recording provider, ordinal and symbol per IAT slot).
"""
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
OBJ = HERE / "obj"
OUT = HERE / "GUIFIXTURE.E32"

# pack_multi.py's default UID3 is the genuine EFILE UID (0x100000bf).  The
# kernel shell's single-owner guard treats that as "already running" and
# refuses the launch, so the fixture must carry its own UID3.  Verified unused
# by any image in genuine/build/ or EUSER.DLL.
FIXTURE_UID3 = 0x10000ABC

GRAPHICS = UP / "oss.FCL.sf.os.graphics"
CLASSICUI = UP / "oss.FCL.sf.mw.classicui"
APPSUPPORT = UP / "oss.FCL.sf.mw.appsupport"

# (provider key, genuine EABI def) -- resolution order.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("ws32", GRAPHICS / "windowing" / "windowserver" / "eabi" / "WS322U.DEF"),
    ("fbscli", GRAPHICS / "fbs" / "fontandbitmapserver" / "eabi" / "FBSCLI2U.DEF"),
    ("bitgdi", GRAPHICS / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF"),
    ("gdi", GRAPHICS / "graphicsdeviceinterface" / "gdi" / "eabi" / "GDI2U.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("apparc", APPSUPPORT / "appfw" / "apparchitecture" / "eabi" / "APPARCU.DEF"),
]

DEFS = ["__GCC32__", "__X86__", "__EPOC32__", "_UNICODE",
        "IMPORT_C=", "EXPORT_C=", "IMPORT_D=", "EXPORT_D=",
        "__NO_THROW=", "TEMPLATE_SPECIALIZATION=template<>",
        "__cdecl=__attribute__((cdecl))", "__fastcall=__attribute__((fastcall))",
        "__stdcall=__attribute__((stdcall))",
        "NONSHARABLE_CLASS(x)=class x", "NONSHARABLE_STRUCT(x)=struct x",
        "_FOFF(c,f)=(((TInt)&(((c*)0x1000)->f))-0x1000)"]
INCS = [
    # prepared case-folded include roots the graphics/uikon chunks maintain
    PORT / "genuine" / "gdi" / "inc",
    PORT / "genuine" / "uikon" / "inc",
    # genuine component headers the fixture includes directly
    GRAPHICS / "windowing" / "windowserver" / "inc",
    GRAPHICS / "fbs" / "fontandbitmapserver" / "inc",
    GRAPHICS / "graphicsdeviceinterface" / "bitgdi" / "inc",
    GRAPHICS / "graphicsdeviceinterface" / "gdi" / "inc",
    APPSUPPORT / "appfw" / "apparchitecture" / "inc",
    APPSUPPORT / "appfw" / "appfw" / "inc",
    CLASSICUI / "lafagnosticuifoundation" / "cone" / "inc",
    CLASSICUI / "commonuisupport" / "uikon" / "coreinc",
    # base + absent-library declarations (existing chunks' import headers,
    # referenced read-only; any NEW header this fixture needs goes in
    # genuine/guifixture/imports/ only)
    EKA / "include",
    KH / "userlibandfileserver" / "fileserver" / "inc",
    KH / "userlibandfileserver" / "domainmgr" / "inc",
    PORT / "build" / "export",
    PORT / "inc",
    PORT / "variant",
    PORT / "genuine" / "gdi" / "imports" / "inc",
    PORT / "genuine" / "appfw" / "imports" / "inc",
    PORT / "genuine" / "uikon" / "imports" / "inc",
    HERE / "imports",
]
FLAGS = ["-m32", "-march=i486", "-Os", "-ffreestanding", "-nostdlib",
         "-fno-pic", "-fno-pie", "-fno-builtin", "-fno-stack-protector",
         "-fno-exceptions", "-fno-rtti", "-fno-threadsafe-statics",
         "-mpreferred-stack-boundary=2", "-fno-common",
         # Match genuine EUSER.DLL's MSVC/Symbian x86 register-return ABI for
         # small structs (TPoint etc.); avoid gcc's hidden-sret arg shift.
         "-freg-struct-return",
         # 16-bit wchar_t so _L() literals are UTF-16 TText like genuine
         # EUSER.DLL's descriptors.
         "-fshort-wchar", "-w"]

CODE_BASE = 0x400000
IAT_ALIGN = 16

# The genuine headers include each other with mixed-case quoted spellings
# (<gdi.h> vs GDI.H), so the include dirs are flattened into a case-folded
# symlink tree first -- the same mechanism genuine/uikon/build_uikon.py uses.
INC_GEN = OBJ / "inc_gen"


def build_include_tree():
    INC_GEN.mkdir(parents=True, exist_ok=True)
    files = []
    for d in INCS:
        if d.is_dir():
            files += sorted(d.iterdir(), key=lambda p: p.name)
    for f in files:
        if not f.is_file() or f.is_symlink():
            continue
        for alias in (f.name, f.name.lower(), f.stem + f.suffix.lower(),
                      f.stem.lower() + f.suffix, f.stem.lower() + f.suffix.lower(),
                      f.stem.upper() + f.suffix.upper()):
            link = INC_GEN / alias
            if not link.exists() and not link.is_symlink():
                try:
                    link.symlink_to(f.resolve())
                except FileExistsError:
                    pass
                except OSError:
                    pass


def run(*args, **kw):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)   # harness libstdc++ breaks host cc1plus
    print("+", " ".join(shlex.quote(str(a)) for a in args), flush=True)
    return subprocess.run([str(a) for a in args], **kw, env=env)


def parse_def(path):
    """name -> 1-based ordinal from a genuine EABI def file."""
    table = {}
    for ln in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(r"\s*(\S+)\s+@\s*(\d+)", ln)
        if m:
            table[m.group(1)] = int(m.group(2))
    return table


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


def main():
    OBJ.mkdir(parents=True, exist_ok=True)
    build_include_tree()
    src = HERE / "guifixture_app.cpp"
    fixture_obj = OBJ / "guifixture_app.o"
    cmd = ["g++"] + FLAGS + ["-include", str(HERE / "imports" / "guifixture_prefix.h")]
    cmd += [f"-D{d}" for d in DEFS] + [f"-I{INC_GEN}"] + [f"-I{i}" for i in INCS]
    cmd += ["-x", "c++", "-c", str(src), "-o", str(fixture_obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")

    start_obj = OBJ / "start.o"
    if run("gcc", "-m32", "-c", str(PORT / "user" / "start.S"),
           "-o", str(start_obj)).returncode:
        raise SystemExit("start.S compile failed")

    pass1 = OBJ / "guifixture_pass1.elf"
    if run("ld", "-m", "elf_i386", "--emit-relocs", "-T",
           str(HERE / "link_guifixture.ld"),
           "--unresolved-symbols=ignore-all", "-o", str(pass1),
           str(start_obj), str(fixture_obj), libgcc()).returncode:
        raise SystemExit("pass1 link failed")

    tables = [(key, parse_def(deff)) for key, deff in PROVIDER_DEFS]
    nm = run("nm", "-u", str(pass1), capture_output=True, text=True)
    undef = sorted({ln.split()[-1] for ln in nm.stdout.splitlines() if ln.strip()})
    imports, unknown = [], []
    for sym in undef:
        for key, table in tables:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unknown.append(sym)
    imports.sort(key=lambda i: (next(k for k, _ in tables if k == i[1]), i[0]))
    print(f"imports={len(imports)} unknown={len(unknown)}", flush=True)
    if unknown:
        raise SystemExit("fail closed: unresolved symbols absent from every "
                         "genuine def: " + ", ".join(unknown[:12]))
    for key, _ in tables:
        n = sum(1 for _, p, _ in imports if p == key)
        if n:
            print(f"    {key}: {n}", flush=True)

    # One call thunk per import: genuine code calls the thunk (R_386_PC32);
    # the thunk jumps through the PE2 IAT slot, which the loader overwrites
    # with the provider's genuine export address.
    thunks = OBJ / "guifixture_thunks.S"
    with thunks.open("w") as f:
        f.write("/* Generated by genuine/guifixture/build_guifixture.py: "
                "PE2 import thunks. */\n.section .text\n")
        for sym, _, _ in imports:
            f.write(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
        f.write('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = OBJ / "guifixture_thunks.o"
    if run("gcc", "-m32", "-c", str(thunks), "-o", str(thunk_obj)).returncode:
        raise SystemExit("thunk asm failed")

    # The thunks grow .text; measure the true end with them linked in before
    # placing the IAT.
    pass2 = OBJ / "guifixture_pass2.elf"
    if run("ld", "-m", "elf_i386", "--emit-relocs", "-T",
           str(HERE / "link_guifixture.ld"),
           "--unresolved-symbols=ignore-all", "-o", str(pass2),
           str(start_obj), str(fixture_obj), str(thunk_obj),
           libgcc()).returncode:
        raise SystemExit("pass2 link failed")
    iat_start = (text_end(pass2) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"pass2 text end {text_end(pass2):#x} -> IAT at {iat_start:#x}",
          flush=True)

    final = OBJ / "guifixture.elf"
    link2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T",
             str(HERE / "link_guifixture.ld"), "-o", str(final)]
    for k, (sym, _, _) in enumerate(imports):
        link2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    link2 += [str(start_obj), str(fixture_obj), str(thunk_obj), libgcc()]
    if run(*link2).returncode:
        raise SystemExit("final link failed")

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)
    spec = ";".join(f"{key}:{','.join(str(o) for o in ords)}"
                    for key, ords in blocks)
    if run("python3", PORT / "genuine" / "pack_multi.py", str(final), str(OUT),
           "--iat-start", hex(iat_start), "--uid3", hex(FIXTURE_UID3),
           "--imports", spec).returncode:
        raise SystemExit("pack failed")
    if run("python3", PORT / "tools" / "e32read.py", str(OUT)).returncode:
        raise SystemExit("E32 validation failed")

    with (HERE / "guifixture_imports.txt").open("w") as f:
        f.write("# provider ordinal symbol (IAT slot order)\n")
        for sym, provider, ordinal in imports:
            f.write(f"{provider} {ordinal} {sym}\n")
    print(f"RESULT: {OUT} ({OUT.stat().st_size} bytes, {len(imports)} imports "
          f"from {len(blocks)} provider(s))")


if __name__ == "__main__":
    main()
