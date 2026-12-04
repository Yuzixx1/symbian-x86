#!/usr/bin/env python3
"""build_featmgr.py -- build the GENUINE FEATMGR.DLL as a PE2 E32 image.

Sources are the unmodified files named by the real MMP
upstream-symbian/oss.FCL.sf.os.persistentdata/featuremgmt/featuremgr/group/
featmgr.mmp (read-only, never written):

  TARGET featmgr.dll, TARGETTYPE dll, UID 0x1000008D 0x10005A2B,
  VENDORID 0x70000001, CAPABILITY All -Tcb
  SOURCEPATH ../src/clientdll: featmgrclient.cpp featmgr.cpp featurecontrol.cpp
                               featmgrtlsdata.cpp featurenotifier.cpp
                               featmgrresourcetester.cpp
  SOURCEPATH ../src/shared:    featurecmn.cpp
  USERINCLUDE  ../src/inc ../inc ../src/clientdll
  LIBRARY euser.lib estor.lib
  -> eabi/featmgru.def (58 positional ordinals, 14 of them ABSENT)

This is the client-side Feature Manager DLL: the image that supplies
FeatureManager::InitializeLibL / UnInitializeLib / FeatureSupported and the
TFeatureEntry / RFeatureControl / CFeatureNotifier API to every S60 component.
AKNPICTOGRAPH.DLL, AVKON.DLL and the rest of the port currently bind three
zero-returning local substitutes for it; with this image resident those become
real PE2 imports bound to genuine featmgru.def ordinals 1/2/3.

Behaviour is genuine and therefore NOT self-contained: the DLL is a client. It
talks to FEATMGRSERVER.EXE over an RSessionBase session
(featmgrclient.cpp: RFeatMgrClient::Connect -> CreateSession, then StartServer
via RLibrary if the server is absent).  When the server is not resident,
CreateSession/StartServer fail and FeatureSupported returns EFalse -- the
upstream fail-closed path, no port invention.  Nothing here fabricates a
feature answer: there is no default-say-yes table, no ROM feature list baked in.

Conventions are the proven genuine-source pipeline (tools/genuine_build.py
compile flags/defines and .def parser, a generated casefold include tree,
positional genuine EABI export table, PE2 packing with one import block per
provider via genuine/pack_multi.py, tools/e32read.py validation), taken from
genuine/aknpictograph (single-DLL loader shape) and genuine/estor (the ABSENT
trap policy a def with reserved ordinals needs).

Export slots: the def declares 58 ordinals.  Ordinals 37..50 are the upstream
``Dummy::ReservedNN`` reservations, spelled ``@ <ord> NONAME ABSENT`` -- the
genuine reference build does not export them either, they exist only to hold
their ordinal positions so later exports keep their numbers.  Those 14 slots are
filled with a trapping stub (push ordinal; jmp E32MissingExportTrap) exactly as
genuine/estor/build_estor.py does.  Any *other* def entry with no implementing
symbol STOPS the build: a slot must never be filled with something that merely
looks genuine, and the trap policy is limited to what the def itself marks
ABSENT.

Usage (from qemu-port/):
  python3 genuine/featmgr/build_featmgr.py
  python3 genuine/featmgr/build_featmgr.py --compile-only
"""
import argparse
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent        # qemu-port/genuine/featmgr
PORT = HERE.parent.parent                     # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"

PDATA = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
FEATMGR = PDATA / "featuremgmt" / "featuremgr"
STORE = PDATA / "persistentstorage" / "store"
APPSRV = REPO / "upstream-symbian" / "oss.FCL.sf.os.ossrv"
APPUTILS = APPSRV / "lowlevellibsandfws" / "apputils"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/parse_def)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from elf2e32 import K_MAX_IMPORT_DLLS  # noqa: E402  (variant/qemu_variant.h)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

INC_GEN = HERE / "inc"          # generated casefold include tree
OBJ = HERE / "obj"
IMPORTS = HERE / "imports"
OUT = PORT / "genuine" / "build"

# --- casefold include tree ---------------------------------------------------
# Linux g++ include lookup is case-sensitive while the genuine sources spell
# Epoc32 headers in their original mixed case (<s32mem.h> for S32MEM.H, ...),
# so the tree carries every spelling by aliasing the real headers, plus the
# component subdirectory the <featmgr/...>-style published includes live in
# (on a device that is epoc32/include/featmgr/).
CASEFOLD_DIRS = {
    "": [FEATMGR / "inc", FEATMGR / "src" / "inc", FEATMGR / "src" / "clientdll",
         STORE / "INC",          # S32MEM.H/S32BUF.H/S32STRM.H (estor.lib)
         APPUTILS / "inc",       # Babitflags.h
         IMPORTS / "inc"],
    "featmgr": [FEATMGR / "inc"],
}

INCLUDE_RE = re.compile(r'#\s*include\s+[<"]([^<">]+)[>"]')

# --- module, one per MMP -----------------------------------------------------
MODULES = {
    # featuremgmt/featuremgr/group/featmgr.mmp
    "featmgr": {
        "kind": "dll",
        "uid2": 0x1000008D, "uid3": 0x10005A2B,
        "mmp": FEATMGR / "group" / "featmgr.mmp",
        "def": FEATMGR / "eabi" / "featmgru.def",
        "sources": [FEATMGR / "src" / "clientdll" / n for n in (
            "featmgrclient.cpp", "featmgr.cpp", "featurecontrol.cpp",
            "featmgrtlsdata.cpp", "featurenotifier.cpp",
            "featmgrresourcetester.cpp",
        )] + [FEATMGR / "src" / "shared" / "featurecmn.cpp"],
        # This chunk's only port glue: the freeing delete that pairs with the
        # genuine User::AllocZL allocator (EUSER exports no operator delete).
        "glue": [IMPORTS / "port_shims.cpp"],
        "incs": [FEATMGR / "inc", FEATMGR / "src" / "inc",
                 FEATMGR / "src" / "clientdll", STORE / "INC", APPUTILS / "inc"],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs, in resolution order.  A provider's import block is bound from
# its genuine EABI .def ordinal order; an import resolves to a provider only
# when that provider's genuine image is resident in genuine/build/ (EUSER is
# the prebuilt resident image and is always bound).
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("estor", STORE / "eabi" / "estor3.def"),
]
ALWAYS_RESIDENT = {"euser"}
# euser.lib = the resident user library; estor.lib = the stream store, named by
# featmgr.mmp's LIBRARY lines.  Nothing else is linked in.

DLL_ENTRY_STUB = """\
/* Generated by build_featmgr.py: DLL entry stub.  An E32 DLL has no process
   entry point and this one needs none (it exports FeatureManager and nothing
   runs at load time); the E32 header's entry offset must still point at valid
   code, so it points here. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_HEADER = """\
/* Generated by build_featmgr.py: PE2 import thunks (one per import slot).
   Each thunk is called normally (R_386_PC32) and jumps through its IAT slot
   (R_386_32 against an SHN_ABS symbol), which the kernel loader overwrites
   with the provider's real export address. */
.section .text
"""

TRAP_TARGET_STUB = """\
/* Generated by build_featmgr.py: target for the 14 def ordinals the genuine
   featmgru.def itself marks ABSENT (Dummy::Reserved03..Reserved16, ordinals
   37..50).  The pushing stub leaves the ordinal in the last stack word, so an
   exception dump names the slot.  int3 + a spin is loud, never silent. */
.section .text
.globl E32MissingExportTrap
.type E32MissingExportTrap, @function
E32MissingExportTrap:
    int3
9:  jmp 9b
.size E32MissingExportTrap, .-E32MissingExportTrap
.section .note.GNU-stack,"",@progbits
"""


# --- shell helpers -----------------------------------------------------------
def run(*args):
    # The harness exports LD_LIBRARY_PATH pointing at its own bundled
    # libstdc++, which breaks the host cc1plus/as; strip it for children.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def libgcc():
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def compile_one(src, obj, incs, defines, flags):
    if src.suffix in (".S", ".s"):
        cmd = ["gcc", "-m32", "-c", str(src), "-o", str(obj)]
    else:
        cmd = [gb.compiler_for(src)] + flags
        cmd += [f"-I{i}" for i in incs if i]
        cmd += [f"-D{d}" for d in defines]
        cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")
    return obj


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


def nm_set(*args):
    r = run("nm", *args)
    return {line.split()[-1] for line in r.stdout.splitlines() if line.split()}


def elf_symbols(blob):
    """Minimal ELF32-i386 symbol table reader: {name: (value, shndx)}."""
    e_shoff, = struct.unpack_from("<I", blob, 32)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, e_shoff + i * e_shentsize)
                for i in range(e_shnum)]
    result = {}
    for sec in sections:
        if sec[1] != 2:  # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:
                       sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, info, _, shndx = \
                struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8",
                                                               "replace")
            if name and shndx != 0:
                result[name] = (value, shndx)
    return result


def text_end(elf):
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shnum, shstr = struct.unpack_from("<HH", blob, 48)
    sections = [struct.unpack_from("<10I", blob, shoff + i * 40)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def build_include_tree(sources):
    """Recreate the epoc32/include layout as an exact-case + alias symlink
    tree, then add an alias for every #include spelling the sources use."""
    (IMPORTS / "inc").mkdir(parents=True, exist_ok=True)
    for sub, dirs in CASEFOLD_DIRS.items():
        d = INC_GEN / sub
        d.mkdir(parents=True, exist_ok=True)
        files = []
        for srcdir in dirs:
            if srcdir.is_dir():
                files += [f for f in srcdir.iterdir() if f.is_file()]
        for f in files:
            for alias in (f.name, f.name.lower(), f.name.upper(),
                          f.stem + f.suffix.lower(),
                          f.stem.lower() + f.suffix,
                          f.stem.upper() + f.suffix.upper(),
                          f.stem[0].lower() + f.stem[1:] + f.suffix,
                          f.stem[0].upper() + f.stem[1:] + f.suffix):
                link = d / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())
        byfold = {}
        for f in files:
            if (d / f.name).is_file() or (d / f.name).is_symlink():
                byfold.setdefault(f.name.lower(), d / f.name)
        scan = list(files) + [s for s in sources if s.exists()]
        for f in scan:
            try:
                text = f.read_text(errors="replace")
            except OSError:
                continue
            for m in INCLUDE_RE.finditer(text):
                inc = m.group(1)
                if "/" in inc or (d / inc).exists():
                    continue
                link = byfold.get(inc.lower())
                if link is not None:
                    alias = d / inc
                    if not alias.exists() and not alias.is_symlink():
                        alias.symlink_to(link.resolve())


def def_absent_ordinals(path):
    """Ordinals the genuine .def marks ABSENT, parsed with the pipeline's own
    DEF_LINE_RE so the ABSENT keyword is read, never inferred."""
    absent = set()
    in_exports = False
    for lineno, line in enumerate(Path(path).read_text(errors="replace")
                                  .splitlines(), 1):
        code = line.split(";", 1)[0].strip()
        if not code:
            continue
        if code.upper().startswith("EXPORTS"):
            in_exports = True
            continue
        if not in_exports:
            continue
        m = gb.DEF_LINE_RE.match(code)
        if not m:
            raise SystemExit(f"{path}:{lineno}: unparseable EXPORTS line: "
                             f"{code!r}")
        if "ABSENT" in (m.group("kw") or "").split():
            absent.add(int(m.group("ord")))
    return absent


def provider_exports(name):
    """[(key, {mangled name: 1-based ordinal})] for every bindable provider.

    A provider is bindable when its genuine EABI .def exists in the workspace
    AND (it is always-resident, i.e. EUSER) or its genuine image is resident in
    genuine/build/.  Anything else falls through to the port stubs."""
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            print(f"warning: provider def missing for {key}: {deff}")
            continue
        if key not in ALWAYS_RESIDENT and \
                not (OUT / f"{key.upper()}.DLL").exists():
            print(f"warning: provider {key} not resident in {OUT} "
                  f"(no {key.upper()}.DLL): its imports become port stubs")
            continue
        if key == name:
            continue
        tables.append((key, {n: o for o, n in gb.parse_def(deff)}))
    return tables


def stub_body(module, symbols):
    body = [f"/* Generated by build_featmgr.py: zero-returning port stubs for "
            f"{module}.  These are genuine *imports* of the upstream source "
            f"whose provider image does not exist in this workspace yet, never "
            f"exports and never feature data.  Manifest: "
            f"obj/{module}_stubs.json. */\n"
            f".section .text\n"]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    return "".join(body)


def build_module(name, mod, compile_only=False):
    incs = [INC_GEN] + list(mod["incs"]) + list(gb.GENUINE_INCLUDES) + \
           [IMPORTS / "inc"]
    defines = list(gb.GENUINE_DEFINES)
    flags = list(gb.COMPILE_FLAGS)
    for src in mod["sources"] + mod.get("glue", []):
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")
    objs = []
    for i, src in enumerate(mod["sources"] + mod.get("glue", [])):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, defines, flags))

    undef = nm_set("-u", *[str(o) for o in objs]) - \
        nm_set("--defined-only", *[str(o) for o in objs]) - {"__divdi3"}
    providers = provider_exports(name)
    order = {key: index for index, (key, _) in enumerate(providers)}
    imports, stubs = [], []
    for sym in sorted(undef):
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            stubs.append(sym)
    imports.sort(key=lambda i: (order.get(i[1], 999), i[0]))
    if len({p for _, p, _ in imports}) > K_MAX_IMPORT_DLLS:
        raise SystemExit(f"[{name}] more than K_MAX_IMPORT_DLLS="
                         f"{K_MAX_IMPORT_DLLS} provider blocks")
    print(f"[{name}] undefined={len(undef)} imports={len(imports)} "
          f"stubs={len(stubs)}")
    for s in stubs:
        print(f"    stub {s}")
    (OBJ / f"{name}_unknown.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")
    # Full manifest the contract test re-derives: every import slot with the
    # provider and the ordinal the genuine EABI .def gives that symbol.
    (OBJ / f"{name}_imports.json").write_text(json.dumps(
        {"module": name,
         "imports": [{"symbol": s, "provider": p, "ordinal": o}
                     for s, p, o in imports]}, indent=1) + "\n")
    if compile_only:
        return None
    return link_and_pack(name, mod, objs, imports, stubs)


def link_and_pack(name, mod, objs, imports, stubs):
    # -- exports --------------------------------------------------------------
    # Positional slots per the genuine eabi/featmgru.def.  A slot may be
    # trapped ONLY when the def itself marks that ordinal ABSENT: anything else
    # with no compiled source stops the build, so an ordinal can never be
    # filled with something that merely looks genuine.
    exports = gb.parse_def(mod["def"])
    absent = def_absent_ordinals(mod["def"])
    defined = nm_set("--defined-only", *[str(o) for o in objs])
    missing = [(ordinal, exp) for ordinal, exp in exports
               if exp not in defined]
    illegal = [(o, n) for o, n in missing if o not in absent]
    if illegal:
        raise SystemExit(f"[{name}] .def exports with no source and not marked "
                         f"ABSENT (refusing to emit a stub or trap export): "
                         f"{illegal}")
    traps = missing

    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = OBJ / f"{name}_export_pad.o"
    if run("gcc", "-m32", "-c", str(pad), "-o", str(pad_obj)).returncode:
        raise SystemExit(f"[{name}] export pad asm failed")
    extra_objs = [pad_obj]

    if traps:
        body = [f"/* Generated by build_featmgr.py: the {len(traps)} export "
                f"slots the genuine eabi/featmgru.def marks ABSENT "
                f"(Dummy::ReservedNN, ordinals "
                f"{','.join(str(o) for o, _ in traps)}).  They hold their "
                f"ordinal positions; they are not API. */\n.section .text\n"]
        for ordinal, exp in traps:
            body.append(f".globl {exp}\n.type {exp}, @function\n{exp}:\n"
                        f"    push ${ordinal}\n    jmp E32MissingExportTrap\n"
                        f".size {exp}, .-{exp}\n")
        body.append('.section .note.GNU-stack,"",@progbits\n')
        extra_objs.append(write_asm(OBJ / f"{name}_traps.S", "".join(body)))
        extra_objs.append(write_asm(OBJ / f"{name}_trap_target.S",
                                    TRAP_TARGET_STUB))
    (OBJ / f"{name}_traps.json").write_text(json.dumps(
        {"module": name,
         "trapped": [{"ordinal": o, "name": n} for o, n in traps],
         "absent_in_def": sorted(absent)}, indent=1) + "\n")
    print(f"[{name}] {len(exports)} genuine export slots, {len(traps)} ABSENT "
          f"in def (trapped), {len(exports) - len(traps)} implemented")

    if stubs:
        stubs_file = IMPORTS / f"{name}_stubs.S"
        stubs_file.write_text(stub_body(name, sorted(stubs)))
        extra_objs.append(write_asm(stubs_file, stubs_file.read_text()))
    else:
        # Stale from an earlier build where a provider was not resident; it is
        # not linked any more, so leaving it would be misleading residue.
        for stale in (IMPORTS / f"{name}_stubs.S",
                      IMPORTS / f"{name}_stubs.o"):
            if stale.exists():
                stale.unlink()
    (OBJ / f"{name}_stubs.json").write_text(json.dumps(
        {"module": name, "stubs": sorted(stubs)}, indent=1) + "\n")

    entry_obj = write_asm(OBJ / f"{name}_entry.S", DLL_ENTRY_STUB)

    thunks = OBJ / f"{name}_thunks.S"
    body = [THUNK_HEADER]
    for sym, _, _ in imports:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    body.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(thunks, "".join(body))

    blocks = []
    for sym, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    script = HERE / "link_dll_featmgr.ld"
    all_objs = [entry_obj] + objs + [thunk_obj] + extra_objs

    # -- pass 1: measure .text (IAT slot symbols are ABS, not yet defined) ----
    pass1 = OBJ / f"{name}_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] + \
        [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit(f"[{name}] pass1 link failed")
    iat_start = (max(text_end(pass1), 0) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[{name}] text end {text_end(pass1):#x} -> IAT at {iat_start:#x} "
          f"({len(imports)} slots from {len(blocks)} provider(s))")

    # -- final link -----------------------------------------------------------
    elf = OBJ / f"{name}.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit(f"[{name}] final link failed")

    symbols = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, exp in exports:
        if exp not in symbols:
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF "
                             f"symbol missing from final link")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
        targets.append(target)

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, mod["uid2"],
                     mod["uid3"],
                     uid_checksum(KDynamicLibraryUidValue, mod["uid2"],
                                  mod["uid3"]))
    flags_v, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags_v | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96,
                     max(text_size, export_dir_off + 4 * len(targets)))
    # No epocstacksize/epocheapsize in featmgr.mmp: keep the E32 defaults
    # (4096 / 1048576 / 8192), exactly as pack_multi stamps them.
    print(f"[{name}] imports={len(imports)} exports={len(targets)} "
          f"iat={iat_start:#x}")
    for sym, provider, ordinal in imports:
        print(f"  import {symbols[sym][0] - CODE_BASE:#06x} {provider} "
              f"@{ordinal} {sym}")
    for ordinal, exp in exports:
        print(f"  export ord {ordinal} {exp}"
              + ("  [ABSENT, trapped]" if (ordinal, exp) in set(traps) else ""))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{name}] -> {out} ({len(blob)} bytes)")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--module", choices=sorted(MODULES), action="append",
                    help="build only this image (repeatable; default all)")
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    modules = args.module or ["featmgr"]
    OBJ.mkdir(parents=True, exist_ok=True)
    IMPORTS.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    all_sources = [s for m in MODULES.values()
                   for s in m["sources"] + m.get("glue", [])]
    build_include_tree(all_sources)

    built, failed = [], []
    for name in modules:
        try:
            out = build_module(name, MODULES[name], args.compile_only)
        except SystemExit as exc:
            print(f"[{name}] FAILED: {exc}", file=sys.stderr)
            failed.append(name)
            continue
        if out:
            if run(sys.executable, TOOLS / "e32read.py", out,
                   "--quiet").returncode:
                raise SystemExit(f"[{name}] e32read rejected {out}")
            print(f"[{name}] e32read: OK")
            built.append(out)
    for out in built:
        print(f"OK {out} ({out.stat().st_size} bytes)")
    if failed:
        raise SystemExit(f"failed modules: {failed}")


if __name__ == "__main__":
    main()
