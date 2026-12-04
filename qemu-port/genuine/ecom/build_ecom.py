#!/usr/bin/env python3
"""build_ecom.py -- build the GENUINE ECOM plug-in framework images as PE2 E32.

Sources are the unmodified files named by the real MMPs in
upstream-symbian/oss.FCL.sf.os.ossrv/lowlevellibsandfws/pluginfw/Framework
(read-only, never written):

  MMPFiles/ECom.mmp        -> frame/{EComSession,ImplementationInformation,
                                    UnloadPolicy,LoadManager,EComEntry,
                                    TlsData}.cpp            -> ecom.dll
  MMPFiles/EComServer.mmp  -> frame/<22 sources>             -> ecomserver.exe

Exports come from the genuine EABI def (Framework/eabi/EComu.def, 41 lines,
already Itanium-mangled, so the name->ELF-symbol map is the identity): ECOM.DLL
keeps UID 0x1000008D/0x10009D8E and UID3 0x10009D8F is the server's.  The server
image carries no export directory -- the genuine EComServerU.def is the
test-build list, and the kernel loader rejects exports on a non-DLL image
(variant/e32load.cpp:407).

Conventions (compile flags, define set, include roots, link scripts, parse_def,
CODE_BASE) are imported from tools/genuine_build.py, the proven genuine-source
pipeline; PE2 packing with N provider blocks is genuine/pack_multi.py, and the
two-pass "exports + many imports" link is the one genuine/uikon/build_uikon.py
established.

What the tree does not contain: the bodies of the libraries ECom.mmp and
EComServer.mmp link (euser, efsrv, estor, ecompatchdata, bafl, domaincli, bsul,
hal) and their SDK headers.  Everything resolvable against a DLL this programme
builds becomes a real PE2 import -- EUSER by the genuine bx86gcc ordinals, EFSRV
by eabi/efsrvu.def, HAL by eabi/halu.def, and stream/store symbols by
eabi/estor3.def in genuine/build/ESTOR.DLL (the retired `stream_shims.cpp` /
`file_streams.cpp` substitutes no longer stand in for ESTOR).  Declarations-only
headers for the rest live in genuine/ecom/imports/inc; symbols they declare that
no genuine object defines get a link stub from genuine/ecom/imports (see
imports/bafl_stub.cpp), recorded per module in obj/<module>_stubs.json so
tools/r1_genuine_ecom_test.py can report how much of each image is genuine code
and how much is port glue.
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/ecom
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
PLUG = UP / "lowlevellibsandfws" / "pluginfw"
FRAME = PLUG / "Framework" / "frame"
FINC = PLUG / "Framework" / "inc"
TESTINC = PLUG / "Test_Bed" / "inc"
BSUL = UP / "lowlevellibsandfws" / "apputils" / "bsul" / "inc"
SACLS = UP / "genericservices" / "systemagent" / "Inc"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/link scripts)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"                  # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- per-module build descriptions (from the MMPs) -------------------------
MODULES = {
    "ecom": {
        "mmp": PLUG / "MMPFiles" / "ECom.mmp",
        "uid2": 0x1000008D, "uid3": 0x10009D8E,
        "type": "dll",
        "def": PLUG / "Framework" / "eabi" / "EComu.def",
        "defines": ["ECOM_CLIENT", "__DLL__"],
        "srcpath": FRAME,
        "sources": [HERE / "portsrc" / "EComSession_port.cpp", "ImplementationInformation.cpp",
                    "UnloadPolicy.cpp", "LoadManager.cpp",
                    "EComEntry.cpp", "TlsData.cpp",
                    # ECom.mmp links ecompatchdata.lib, and this is that
                    # library's only source (MMPFiles/EComPatchData.mmp): the
                    # patchable KListImplBufferSize and its Get() accessor.
                    "EcomPatchData.cpp"],
        "incs": [FINC, FRAME, TESTINC],
    },
    "ecomserver": {
        "mmp": PLUG / "MMPFiles" / "EComServer.mmp",
        "uid2": 0x1000008D, "uid3": 0x10009D8F,
        "type": "exe",
        "def": None,                    # EXE: the loader rejects exports
        "defines": ["__EXE__"],
        "srcpath": FRAME,
        "extra": [HERE / "port_entry.cpp",
                  BSUL.parent / "src" / "ccacheddriveinfo.cpp",
                  KH / "userlibandfileserver" / "domainmgr" / "src" / "domaincli.cpp"],
        "sources": ["EComServerStart.cpp", HERE / "portsrc" / "EComServer_port.cpp",
                    # EComServerSession.cpp is compiled from the port-local
                    # observation-only copy (portsrc/): the ListImplementations
                    # externalization dump (ECOMSRV-EXT) for the uid-0 client
                    # reconstruction seen on 2026-12-02.  Otherwise byte-identical
                    # to the upstream file.
                    HERE / "portsrc" / "EComServerSession_port.cpp", "resolvercache.cpp",
                    HERE / "portsrc" / "Registrar_port.cpp", HERE / "portsrc" / "RegistryData_port.cpp", "DefaultResolver.cpp",  # PORT-DIAG
                    HERE / "portsrc" / "RegistryResolveTransaction_port.cpp",
                    "ParseImplementationData.cpp", "Discoverer.cpp",
                    "BackupNotifier.cpp", "DowngradePath.cpp",
                    "ImplementationInformation.cpp", "RomOnlyResolver.cpp",
                    "EComEntry.cpp", "clientrequest.cpp", "EComEntryBase.cpp",
                    "ServerStartupManager.cpp", "DriveInfo.cpp",
                    "FileUtils.cpp", "EComPerformance.cpp",
                    "EComPatchDataConstantv2.cpp"],
        "incs": [FINC, FRAME, TESTINC],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs an image may import from, in resolution order: the genuine libs
# this programme builds, each with the def its own build exported from.
PROVIDERS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
    ("hal", KH / "halservices" / "hal" / "eabi" / "halu.def"),
    # the genuine stream store: stream/store symbols bind ESTOR.DLL ordinals
    ("estor", REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
     / "persistentstorage" / "store" / "eabi" / "estor3.def"),
    # the genuine BAFL: resource-file/reader calls bind BAFL.DLL ordinals.
    # The retired imports/bafl_stub.cpp stand-ins (CResourceFile/RResourceReader
    # over raw .rsc bytes, RResourceArchive, BaflUtils) misparsed genuine RCOMP
    # output (32-bit string counts, no offset table, no compressed-unicode
    # expansion), so the genuine stdplugin registration 2001b70b.rsc failed
    # ParseL with KErrEof and WSERV kept iRenderStages NULL.  BAFL.DLL is the
    # genuine parser (BaRscImpl: offset table + DecompressUnicodeL).
    ("bafl", REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv" /
     "lowlevellibsandfws" / "apputils" / "eabi" / "BAFLu.DEF"),
]

# Casefold include tree: Symbian include spelling is case-insensitive on the
# reference platforms, and <ecom/ecom.h> means the exported epoc32/include
# layout.  Rebuilt on every run (git-ignored), so the tree's own spelling stays
# untouched.
CASEFOLD_DIRS = {
    "ecom": (FINC, (".h", ".inl", ".rh", ".hrh")),
    "bsul": (BSUL, None),
    # the genuine stream store's headers, casefolded into INC_GEN/store
    "store": (REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
              / "persistentstorage" / "store" / "INC", None),
    # the genuine BAFL headers, casefolded into INC_GEN/bafl (apputils/inc);
    # the retired imports/inc bafl substitutes shadowed these declarations
    "bafl": (UP / "lowlevellibsandfws" / "apputils" / "inc", None),
}
CASEFOLD_FILES = {                  # <name> -> genuine header of that role
    "sacls.h": SACLS / "SaCls.h",
    "saclscommon.h": SACLS / "SaClsCommon.h",
    "saclsdefines.h": SACLS / "SaClsDefines.h",
}

ENTRY_STUB = """/* Generated by genuine/ecom/build_ecom.py: DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

STUB_HEADER = """/* Generated by genuine/ecom/build_ecom.py: link stubs for symbols the
   genuine ECOM sources call but that no genuine object in this image defines --
   the bodies live in libraries the tree does not contain (ecompatchdata, bafl,
   domaincli, bsul, and any EUSER/EFSRV/HAL/ESTOR ordinal that is not in the
   genuine def).  Each one is a named symbol returning KErrNone/zero; see
   obj/{module}_stubs.json. */
"""


def build_include_tree():
    for sub, (srcdir, suffixes) in CASEFOLD_DIRS.items():
        target = INC_GEN / sub
        target.mkdir(parents=True, exist_ok=True)
        if not srcdir.is_dir():
            raise SystemExit(f"missing include source: {srcdir}")
        for f in sorted(srcdir.iterdir()):
            if not f.is_file():
                continue
            if suffixes and f.suffix not in suffixes:
                continue
            for alias in {f.name, f.name.lower()}:
                link = target / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())
    for name, src in CASEFOLD_FILES.items():
        if not src.is_file():
            raise SystemExit(f"missing include source: {src}")
        link = INC_GEN / name
        if not link.exists() and not link.is_symlink():
            link.symlink_to(src.resolve())


def run(*args, **kw):
    # The harness exports an LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus.  Strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode and kw.get("echo", True):
        sys.stderr.write(r.stdout + r.stderr)
    return r


def includes_for(mod):
    return (list(mod["incs"]) + [INC_GEN,
            # the genuine BAFL headers, casefolded into INC_GEN/bafl by
            # build_include_tree (CASEFOLD_DIRS["bafl"]); they precede
            # imports/inc so the genuine declarations win for the bafl
            # provider's ordinals.
            INC_GEN / "bafl",
            IMPORTS / "inc",
            # the genuine stream store's headers, casefolded into INC_GEN/store
            # by build_include_tree (CASEFOLD_DIRS["store"])
            INC_GEN / "store",
            KH / "userlibandfileserver" / "fileserver" / "inc",
            KH / "halservices" / "hal" / "inc",
            KH / "userlibandfileserver" / "domainmgr" / "inc"]
            + list(gb.GENUINE_INCLUDES))


def compiler_for(src):
    # ".c" is C, everything else here is C++ (".C" is the old C++ spelling).
    if src.suffix == ".c":
        return "gcc"
    return "g++"


def compile_one(src, obj, incs, defines, flags=None):
    src = Path(src)
    cmd = [compiler_for(src)] + (flags or gb.COMPILE_FLAGS)
    # The prefix header is C++-only: assembler (user/start.S) and C
    # (user/runtime.c) sources must not see it.
    if src.suffix not in (".S", ".s", ".asm", ".c"):
        cmd += ["-include", str(IMPORTS / "ecom_prefix.h")]
    cmd += [f"-I{i}" for i in incs]
    cmd += [f"-D{d}" for d in defines]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")
    return Path(obj)


def nm_set(*args):
    r = run("nm", *args)
    out = set()
    for line in r.stdout.splitlines():
        parts = line.split()
        if parts:
            out.add(parts[-1])
    return out


def defined_symbols(objs):
    return nm_set("--defined-only", *objs)


def undefined_in(objs):
    return nm_set("-u", *objs)


def provider_tables():
    out = []
    for key, deff in PROVIDERS:
        if not deff.exists():
            raise SystemExit(f"missing provider def: {deff}")
        out.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return out


def write_asm(name, text):
    path = OBJ / name
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", path, "-o", obj).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def text_end(elf):
    blob = Path(elf).read_bytes()
    shoff = struct.unpack_from("<I", blob, 32)[0]
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40) for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def elf_symbols(blob):
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:                       # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, info, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def stub_body(module, symbols):
    body = [STUB_HEADER.replace("{module}", module), ".section .text\n"]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    return "".join(body)


def build_module(name, mod, providers, compile_only=False):
    incs = includes_for(mod)
    defines = list(gb.GENUINE_DEFINES) + ["TEMPLATE_SPECIALIZATION=template<>"] + \
        list(mod["defines"])
    sources = [mod["srcpath"] / s for s in mod["sources"]]
    sources += list(mod.get("extra", []))
    sources += sorted(p for p in IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, defines))

    # --- link-time startup for an EXE; a DLL needs only an entry symbol -----
    if mod["type"] == "dll":
        objs.insert(0, write_asm(f"{name}_entry.S", ENTRY_STUB))
    else:
        for src in (PORT / "user" / "start.S", PORT / "user" / "runtime.c"):
            objs.append(compile_one(src, OBJ / f"{name}_port_{src.stem}.o",
                                    incs, defines))

    # --- resolve every undefined symbol against a provider, or stub it ------
    undef = undefined_in([str(o) for o in objs]) - defined_symbols([str(o) for o in objs])
    order = {key: index for index, (key, _) in enumerate(PROVIDERS)}
    imports, stubs = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":
            continue                                   # libgcc
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], -1), i[0]))
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} stubs={len(stubs)}",
          flush=True)
    if compile_only:
        for s in stubs:
            print(f"    stub {s}")
        return None

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    stub_obj = write_asm(f"{name}_stubs.S", stub_body(name, stubs))
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": stubs,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports]}, indent=1) + "\n")

    # --- exports (DLL only) -------------------------------------------------
    exports, mapping, traps = [], {}, []
    if mod["def"]:
        exports = gb.parse_def(mod["def"])
        mapping = dict(mod.get("export_map", {}))
        defined = defined_symbols([str(o) for o in objs])
        traps = [(o, n) for o, n in exports if mapping.get(n, n) not in defined]
        pad = OBJ / f"{name}_export_pad.s"
        pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                       ".global _genuine_export_base\n_genuine_export_base:\n"
                       f".space {4 * len(exports)}\n")
        objs.append(compile_one(pad, OBJ / f"{name}_export_pad.o", incs, defines))
        if traps:
            body = ["/* Generated by genuine/ecom/build_ecom.py: unimplemented "
                    "genuine export slots. */\n.section .text\n"]
            seen = set()
            for ordinal, exp in traps:
                if exp in seen:
                    continue
                seen.add(exp)
                body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                            f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                            f".size {exp}, .-{exp}\n")
            body.append('.section .note.GNU-stack,"",@progbits\n')
            objs.append(write_asm(f"{name}_traps.S", "".join(body)))
        (OBJ / f"{name}_traps.json").write_text(json.dumps(
            {"module": name,
             "trapped": [{"ordinal": o, "name": n} for o, n in traps]},
            indent=1) + "\n")
        print(f"[{name}] {len(exports)} genuine export slots, "
              f"{len(traps)} with no implementing symbol (trapped)", flush=True)

    # --- thunks: genuine code calls the symbol, the symbol jumps the slot ---
    # Built BEFORE the measuring link: the thunks are code in .text, so the IAT
    # has to start after them, not after the genuine sources alone.
    thunk_body = ["/* Generated by genuine/ecom/build_ecom.py: PE2 import "
                  "thunks, one per import slot. */\n.section .text\n"]
    for sym, _, _ in imports:
        thunk_body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                          f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunk_body.append('.section .note.GNU-stack,"",@progbits\n')
    objs.append(write_asm(f"{name}_thunks.S", "".join(thunk_body)))
    objs.append(stub_obj)
    # Trap target for unimplemented genuine export slots: the pushing stub
    # leaves the ordinal in the last stack word, so an exception dump names the
    # slot.  int3 + a spin is loud, not silent.
    if traps:
        objs.append(write_asm(f"{name}_trap_target.S",
                              '.section .text\n.globl E32MissingExportTrap\n'
                              '.type E32MissingExportTrap, @function\n'
                              'E32MissingExportTrap:\n    int3\n'
                              '9:  jmp 9b\n'
                              '.size E32MissingExportTrap, .-E32MissingExportTrap\n'
                              '.section .note.GNU-stack,"",@progbits\n'))

    # --- pass 1: find where .text ends, so the IAT can follow it -----------
    script = HERE / ("link_dll_ecom.ld" if mod["type"] == "dll" else "link_exe_ecom.ld")
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots / {len(blocks)} provider(s))", flush=True)

    # --- pass 2: real link with the IAT symbols bound ----------------------
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script), "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets, export_dir_off = [], None
    if exports:
        for ordinal, exp in exports:
            sym = mapping.get(exp, exp)
            if sym not in symbols:
                raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF symbol "
                                 f"{sym!r} not found")
            target = symbols[sym][0] - CODE_BASE
            if not 0 <= target < iat_start:
                raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
            targets.append(target)
        export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
        if export_dir_off + 4 * len(targets) > iat_start:
            raise SystemExit(f"[{name}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"],
                                     heap_min=0x30000, heap_max=0x200000))
    uid1 = KDynamicLibraryUidValue if mod["type"] == "dll" else 0x1000007A
    struct.pack_into("<4I", blob, 0, uid1, mod["uid2"], mod["uid3"],
                     uid_checksum(uid1, mod["uid2"], mod["uid3"]))
    flags, = struct.unpack_from("<I", blob, 44)
    if mod["type"] == "dll":
        struct.pack_into("<I", blob, 44, flags | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    if targets:
        exp_off = code_off + export_dir_off
        struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
        struct.pack_into("<II", blob, 88, exp_off, len(targets))
        text_size, = struct.unpack_from("<i", blob, 96)
        struct.pack_into("<i", blob, 96, max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / (f"{name.upper()}.DLL" if mod["type"] == "dll"
                 else f"{name.upper()}.E32")
    out.write_bytes(blob)
    print(f"[{name}] exports={len(targets)} iat={iat_start:#x} -> {out} "
          f"({len(blob)} bytes)", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default both)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    modules = args.module or ["ecom", "ecomserver"]
    build_include_tree()
    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)

    providers = provider_tables()
    built = []
    for name in modules:
        out = build_module(name, MODULES[name], providers, args.compile_only)
        if out:
            r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
            if r.returncode:
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK", flush=True)
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
