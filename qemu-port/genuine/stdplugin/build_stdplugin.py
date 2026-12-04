#!/usr/bin/env python3
"""build_stdplugin.py -- build the GENUINE window-server standard plugin
2001B70B.DLL (UID2 0x10009D8D ECOM-plugin, UID3 0x2001B70B) as a PE2 E32 image.

Sources are the unmodified upstream files of
upstream-symbian/oss.FCL.sf.os.graphics/windowing/windowserver/nonnga/stdplugin
(read-only, compiled FROM here), the WSERV render-stage plugin package of the
genuine classic window server (stdplugin.mmp's target "wsstdplugins"):
the three implementations CWsPluginManager loads by default
("FLICKERBUFFER STD DEFAULTFADER", wspluginmanager.cpp:66):

  0x2001B70A  CStdRenderStageFactory -> CStdRenderStage   the render stage
              CScreenRedraw::OnAnimation() draws through: iRenderStages->Begin()
  0x2001B70C  CFbRenderStageFactory -> CFbRenderStage   the flicker-free
              back-buffer render stage
  0x2001B70D  CFader                                   the default bitgdi fader

Why this DLL matters: CWsScreenRedraw::ConstructL builds the screen's render
stages through CWsPluginManager::FindNamedImplementation, and when no factory
is found it *succeeds* with iRenderStages still NULL -- the measured WSERV
death: the first scheduled redraw (CScreenRedraw::OnAnimation, WSERV+0x191d2,
"call *0xc(%edx)") dereferenced that NULL as a vtable, jumped through a wild
pointer into the kernel heap and took a ring-3 #PF (cr2=0x6001030a,
eip=0x01030c18), KERN-EXEC -2.  The genuine resolution path is ECOM
(wspluginmanager.cpp CreatePluginL -> REComSession::CreateImplementationL),
so the port builds this genuine plugin and stages it where the genuine ECOM
Discoverer scans for it: \\sys\\bin\\2001B70B.DLL (SaveSecurityInfoL's
RLibrary::GetInfo check) and \\resource\\plugins\\2001b70b.rsc (the registry
resource compiled from the same package's 2001B70B.rss by the host RCOMP).

Conventions (compile flags, define set, include roots, two-pass IAT link,
PE2 packing, export-directory patch, e32read validation) come from
genuine/wserv/build_wserv.py via genuine/aknlayout2/build_aknlayout2.py; the
casefold include tree is the window-server one (genuine/wserv/inc, generated
by build_wserv.build_include_tree), because the plugin compiles against the
same Graphics interface headers WSERV.E32 does -- the plugin's CWsPlugin /
CWsRenderStage subclasses must be ABI-identical to the classes the server
calls through.

Usage (from qemu-port/):
  python3 genuine/stdplugin/build_stdplugin.py
  python3 genuine/stdplugin/build_stdplugin.py --compile-only
"""
import argparse
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # genuine/stdplugin
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))
sys.path.insert(0, str(PORT / "genuine" / "wserv"))

import genuine_build as gb            # noqa: E402  (flags/defines/link scripts)
import pack_multi                     # noqa: E402  (PE2 packer)
import build_wserv                    # noqa: E402  (the wserv include tree)
from mke32 import (                    # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
STDSRC = (UP / "windowing" / "windowserver" / "nonnga" / "stdplugin")

NAME = "stdplugin"
OUT_NAME = "2001B70B.DLL"     # file name IS the dll_uid the registry rsc pairs with
UID2 = 0x10009D8D              # KUidDll / ECOM plugin UID2
UID3 = 0x2001B70B             # the plugin package dll_uid (2001B70B.rss)
IAT_ALIGN = 16
CODE_BASE = 0x400000
OBJ = HERE / "obj"
OUT = PORT / "genuine" / "build"

# stdplugin.mmp's source set (upstream, unmodified).
SOURCES = [
    "stdplugin.cpp",
    "stdrenderstage.cpp",
    "stdrenderstagefactory.cpp",
    "fbrenderstage.cpp",
    "fbrenderstagefactory.cpp",
    "fader.cpp",
]

# The sole EXPORT_C in the package (stdplugin.cpp); ECOM resolves a plugin DLL
# through ImplementationGroupProxy at ordinal 1.
EXPORTS = [(1, "_Z24ImplementationGroupProxyRi")]

# Provider DLLs the plugin imports from -- the same genuine set WSERV.E32
# binds against, because the plugin's CWsPlugin/CWsRenderStage base classes
# and its CFbsBitGc calls live there (WSGRAPHICDRAWER.DLL / BITGDI.DLL,
# staged alongside ECOM.DLL and the rest of the S60 chain).
KH = REPO / "kernelhwsrv"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.graphics"
PROVIDER_DEFS = [
    ("euser", KH / "kernel" / "eka" / "bx86gcc" / "euseru.def"),
    ("wsgraphicdrawer",
     UP / "windowing" / "windowserver" / "eabi" / "GRAPHICDRAWERU.DEF"),
    ("bitgdi",
     UP / "graphicsdeviceinterface" / "bitgdi" / "eabi" / "BITGDI2U.DEF"),
]

# The wserv casefold include tree (generated; identical to the one WSERV.E32
# compiles against) plus the plugin's own directory and the ECOM headers
# (<ecom/implementationproxy.h>).  imports/inc carries the port substitute
# headers the wserv view itself needs (fntstore.h et al.), same as
# build_wserv.includes_for().
INCS = [build_wserv.INC_GEN, STDSRC,
        PORT / "genuine" / "ecom" / "inc"] + list(gb.GENUINE_INCLUDES) + \
    [PORT / "genuine" / "wserv" / "imports" / "inc"]

DEFINES = list(gb.GENUINE_DEFINES)

ENTRY_STUB = """/* Generated by build_stdplugin.py: DLL entry stub. A PLUGIN DLL does
   no work at load; the E32 header only needs a valid entry offset. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""


def run(*args, echo=True):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)   # harness libstdc++ breaks host g++
    r = subprocess.run([str(a) for a in args], capture_output=True,
                       text=True, env=env)
    if r.returncode and echo:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    entsize, shnum, shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * entsize)
                for i in range(shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strsec = sections[sec[6]]
        strings = blob[strsec[4]:strsec[4] + strsec[5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from(
                "<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                                "replace")
            if name and shndx:
                result[name] = value
    return result


def text_end(elf):
    """End of .text as a code-relative offset (ELF vaddr - CODE_BASE)."""
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + 40 * i)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def defined_symbols(objs):
    r = run("nm", "--defined-only", *objs, echo=False)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def undefined_symbols(objs):
    r = run("nm", "-u", *objs, echo=False)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", path, "-o", obj).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def libgcc():
    return Path(run("gcc", "-m32", "-print-libgcc-file-name",
                    echo=False).stdout.strip())


def build(compile_only=False):
    # The same generated include view WSERV.E32 compiles against (idempotent;
    # rebuilding it here keeps this build standalone against a cleaned tree).
    build_wserv.build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    sources = [STDSRC / s for s in SOURCES]
    sources += sorted(p for p in (HERE / "imports").glob("*.cpp"))
    for s in sources:
        if not s.exists():
            raise SystemExit(f"missing source: {s}")
    print(f"[{NAME}] stdplugin.mmp: {len(sources)} genuine sources")
    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{NAME}_{src.stem}_{i}.o"
        print(f"[{NAME}] compile {src.relative_to(REPO)}")
        cc = "g++"
        cmd = [cc] + gb.COMPILE_FLAGS
        cmd += [f"-I{inc}" for inc in INCS]
        cmd += [f"-D{d}" for d in DEFINES]
        cmd += ["-c", src, "-o", obj]
        if run(*cmd).returncode:
            raise SystemExit(f"compile failed: {src}")
        objs.append(obj)

    undef = undefined_symbols(objs) - defined_symbols(objs)
    providers = []
    for key, deff in PROVIDER_DEFS:
        table = {}
        for ordinal, exp in gb.parse_def(deff):
            table.setdefault(exp, ordinal)
        providers.append((key, table))
    imports, unknown = [], []
    for sym in sorted(undef):
        if sym in ("__divdi3", "__udivdi3", "__moddi3", "__umoddi3"):
            continue                       # libgcc
        for key, table in providers:
            if sym in table:
                imports.append((key, sym, table[sym]))
                break
        else:
            unknown.append(sym)
    provider_order = {key: i for i, (key, _) in enumerate(PROVIDER_DEFS)}
    imports.sort(key=lambda imp: (provider_order[imp[0]], imp[1]))
    print(f"[{NAME}] imports: {len(imports)} from providers, "
          f"{len(unknown)} unresolved")
    for s in unknown:
        print(f"    unresolved {s}")
    if compile_only:
        return None
    if unknown:
        raise SystemExit(f"[{NAME}] unresolved symbols with no provider/stub")

    defined = defined_symbols(objs)
    missing = [(o, e) for o, e in EXPORTS if e not in defined]
    if missing:
        raise SystemExit(f"[{NAME}] exports missing from objects: {missing}")

    pad = OBJ / f"{NAME}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(EXPORTS)}\n")
    pad_obj = OBJ / f"{NAME}_export_pad.o"
    cc_cmd = ["gcc"] + gb.COMPILE_FLAGS + ["-c", pad, "-o", pad_obj]
    if run(*cc_cmd).returncode:
        raise SystemExit("export pad compile failed")
    entry_obj = write_asm(OBJ / f"{NAME}_entry.S", ENTRY_STUB)

    thunk_body = [f"/* Generated by build_stdplugin.py: PE2 import thunks, "
                  "one per IAT slot. */\n.section .text\n"]
    for _, sym, _ in imports:
        thunk_body.append(
            f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
            f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / f"{NAME}_thunks.S", "".join(thunk_body))

    blocks = []
    for key, _, ordinal in imports:
        if not blocks or blocks[-1][0] != key:
            blocks.append((key, []))
        blocks[-1][1].append(ordinal)

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + objs + [thunk_obj, pad_obj]
    pass1 = OBJ / f"{NAME}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", script,
           "--unresolved-symbols=ignore-all", "-o", pass1,
           *all_objs, libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{NAME}] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{NAME}] text end {text_end(pass1):#x} -> IAT {iat_start:#x} "
          f"({len(imports)} slots)")

    elf = OBJ / f"{NAME}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", script, "-o", elf]
    ld2 += [f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}"
            for k, (_, sym, _) in enumerate(imports)]
    ld2 += [*all_objs, libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{NAME}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in EXPORTS:
        if exp not in symbols:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp} not in ELF")
        target = symbols[exp] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{NAME}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{NAME}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=UID3))
    struct.pack_into("<4I", blob, 0,
                     KDynamicLibraryUidValue, UID2, UID3,
                     uid_checksum(KDynamicLibraryUidValue, UID2, UID3))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into(f"<{len(targets)}I", blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<I", blob, 96)
    struct.pack_into("<I", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off])))
    out = OUT / OUT_NAME
    out.write_bytes(blob)
    print(f"[{NAME}] exports={len(targets)} dir=code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile and report imports; no link/pack")
    args = ap.parse_args()
    out = build(compile_only=args.compile_only)
    if out:
        r = run(sys.executable, PORT / "tools" / "e32read.py", out)
        if r.returncode:
            raise SystemExit(f"[{NAME}] e32read rejected {out}")
        print(f"[{NAME}] e32read OK")


if __name__ == "__main__":
    main()
