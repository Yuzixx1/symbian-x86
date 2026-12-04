#!/usr/bin/env python3
"""build_estor.py -- build the GENUINE ESTOR stream-store DLL as PE2 E32.

Sources are the unmodified files named by the real MMP
upstream-symbian/oss.FCL.sf.os.persistentdata/persistentstorage/store/BMAKE/
ESTOR.MMP (read-only, never written):

  UBTREE/ UB_FIX UB_INL UB_KEY UB_NODE UB_TREE UB_UTL
  UCONT/  UC_SET UC_UTL
  UCRYPT/ UE_FLTR UE_STOR UE_STRM UE_UTL
  UFILE/  UF_BUF UF_DICT UF_DIR UF_PERM UF_STOR UF_STRM UF_UTL
  ULIB/   UL_UTL
  UMEM/   UM_BUF UM_STOR UM_STRM UM_UTL
  UPAGE/  UP_CACHE UP_FILE UP_PAGE UP_STOR UP_UTL
  USTOR/  UT_COLL UT_DICT UT_EMBED UT_MAP UT_PERM UT_STOR UT_STRM UT_SWZ
          UT_UTL UT_Iter.cpp
  USTRM/  US_BUF US_FLTR US_FRAME US_FUNC US_HOST US_IO US_SHARE US_STRM
          US_UTL US_UCMP

ESTOR.DLL keeps the MMP's UIDs 0x1000008D/0x10003B0D and exports its genuine
EABI def, eabi/estor3.def (771 ordinals, already Itanium-mangled, so the
name->ELF-symbol map is the identity).  Export slots whose implementing symbol
the compiled objects do not define are TRAPPED (push ordinal; int3), exactly as
genuine/ecom/build_ecom.py does for unimplemented EComu.def slots.

Two define-set notes, both recorded in genuine/estor/README.md:

* _FOFF(c,f) uses the genuine `(TInt)&((c*)0)->f)` form, not the
  tools/genuine_build.py `__builtin_offsetof` form: UBTREE/UB_INL.CPP:200
  indexes iKey[Align4(aSize)] inside _FOFF with a runtime value, which
  __builtin_offsetof rejects ("call to non-constexpr function").
* The weakcrypto headers <pbe.h> / <pbedata.h> / <pbencryptor.h> are not in
  this workspace; declarations-only substitutes live in genuine/estor/
  imports/inc.  The three classes estor itself implements (CPBAuthData,
  CPBEncryptParms, CPBEncryptionData) are declared there with the members
  UE_STRM.CPP defines; pbe.dll-only interfaces (CPBEncryptor/CPBDecryptor,
  CPBEncryptSet) stay abstract.  The pbe.dll-shaped virtuals estor cannot
  supply leave KErrNotSupported from imports/estor_shims.cpp.

Conventions (compile flags, define set, include roots, parse_def, CODE_BASE)
are imported from tools/genuine_build.py; PE2 packing with N provider blocks is
genuine/pack_multi.py; the two-pass "exports + many imports" link is the one
genuine/uikon/build_uikon.py established.  Provider DLLs: EUSER (genuine
bx86gcc/euseru.def) and EFSRV (userlibandfileserver/fileserver/eabi/efsrvu.def).

Usage (from qemu-port/):
  python3 genuine/estor/build_estor.py
  python3 genuine/estor/build_estor.py --compile-only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/estor
PORT = HERE.parent.parent                       # qemu-port
REPO = PORT.parent
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
UP = REPO / "upstream-symbian" / "oss.FCL.sf.os.persistentdata"
STORE = UP / "persistentstorage" / "store"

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
FSRV_INC = KH / "userlibandfileserver" / "fileserver" / "inc"

# --- the ESTOR.MMP source list (sourcepath ../<dir>) ------------------------
MODULES = {
    "estor": {
        "mmp": STORE / "BMAKE" / "ESTOR.MMP",
        "uid2": 0x1000008D, "uid3": 0x10003B0D,
        "type": "dll",
        "def": STORE / "eabi" / "estor3.def",
        "defines": ["__DLL__"],
        "sources": [
            "UBTREE/UB_FIX.CPP", "UBTREE/UB_INL.CPP", "UBTREE/UB_KEY.CPP",
            "UBTREE/UB_NODE.CPP", "UBTREE/UB_TREE.CPP", "UBTREE/UB_UTL.CPP",
            "UCONT/UC_SET.CPP", "UCONT/UC_UTL.CPP",
            "UCRYPT/UE_FLTR.CPP", "UCRYPT/UE_STOR.CPP", "UCRYPT/UE_STRM.CPP",
            "UCRYPT/UE_UTL.CPP",
            "UFILE/UF_BUF.CPP", "UFILE/UF_DICT.CPP", "UFILE/UF_DIR.CPP",
            "UFILE/UF_PERM.CPP", "UFILE/UF_STOR.CPP", "UFILE/UF_STRM.CPP",
            "UFILE/UF_UTL.CPP",
            "ULIB/UL_UTL.CPP",
            "UMEM/UM_BUF.CPP", "UMEM/UM_STOR.CPP", "UMEM/UM_STRM.CPP",
            "UMEM/UM_UTL.CPP",
            "UPAGE/UP_CACHE.CPP", "UPAGE/UP_FILE.CPP", "UPAGE/UP_PAGE.CPP",
            "UPAGE/UP_STOR.CPP", "UPAGE/UP_UTL.CPP",
            "USTOR/UT_COLL.CPP", "USTOR/UT_DICT.CPP", "USTOR/UT_EMBED.CPP",
            "USTOR/UT_MAP.CPP", "USTOR/UT_PERM.CPP", "USTOR/UT_STOR.CPP",
            "USTOR/UT_STRM.CPP", "USTOR/UT_SWZ.CPP", "USTOR/UT_UTL.CPP",
            "USTOR/UT_Iter.cpp",
            "USTRM/US_BUF.CPP", "USTRM/US_FLTR.CPP", "USTRM/US_FRAME.CPP",
            "USTRM/US_FUNC.CPP", "USTRM/US_HOST.CPP", "USTRM/US_IO.CPP",
            "USTRM/US_SHARE.CPP", "USTRM/US_STRM.CPP", "USTRM/US_UTL.CPP",
            "USTRM/US_UCMP.CPP",
        ],
    },
}

CODE_BASE = gb.CODE_BASE          # 0x400000
IAT_ALIGN = 16

# Provider DLLs an image may import from, in resolution order: the genuine libs
# this programme builds, each with the def its own build exported from.
PROVIDERS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
    ("efsrv", KH / "userlibandfileserver" / "fileserver" / "eabi" / "efsrvu.def"),
]

# The genuine store INC headers are spelled UPPERCASE (S32STD.H) while the
# sources include them with lowercase angle brackets (<s32std.h>).  A symlink
# tree of both spellings reconstructs the epoc32/include behaviour; generated
# on every run, sources stay untouched.
CASEFOLD_DIRS = {
    "store": STORE / "INC",
}


def build_include_tree():
    for sub, srcdir in CASEFOLD_DIRS.items():
        target = INC_GEN / sub
        target.mkdir(parents=True, exist_ok=True)
        if not srcdir.is_dir():
            raise SystemExit(f"missing include source: {srcdir}")
        for f in sorted(srcdir.iterdir()):
            if not f.is_file():
                continue
            for alias in {f.name, f.name.lower()}:
                link = target / alias
                if not link.exists() and not link.is_symlink():
                    link.symlink_to(f.resolve())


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
    return ([INC_GEN / "store", STORE / "INC", IMPORTS / "inc", FSRV_INC,
             INC_GEN]
            + list(gb.GENUINE_INCLUDES))


def defines_for(mod):
    # gb.GENUINE_DEFINES carries the __builtin_offsetof _FOFF; estor's UB_INL
    # uses a runtime index inside _FOFF, which only the genuine address-of
    # form accepts (see module docstring).  Swap that one define.
    defines = [d for d in gb.GENUINE_DEFINES
               if not d.startswith("_FOFF(")]
    defines.append("_FOFF(c,f)=((TInt)&((c*)0)->f)")
    defines += list(mod["defines"])
    return defines


def compile_one(src, obj, incs, defines, flags=None):
    src = Path(src)
    cmd = ["g++"] + (flags or gb.COMPILE_FLAGS)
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
    body = [f"/* Generated by genuine/estor/build_estor.py: link stubs for symbols the\n"
            f"   genuine store sources reference but no genuine object defines\n"
            f"   ({module}).  See obj/{module}_stubs.json. */\n",
            ".section .text\n"]
    for sym in symbols:
        body.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                    "    xor %eax, %eax\n    ret\n"
                    f".size {sym}, .-{sym}\n")
    return "".join(body)


ENTRY_STUB = """/* Generated by genuine/estor/build_estor.py: DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""


def build_module(name, mod, providers, compile_only=False):
    incs = includes_for(mod)
    defines = defines_for(mod)
    sources = [STORE / s for s in mod["sources"]]
    sources += sorted(p for p in IMPORTS.glob("*.cpp"))
    for src in sources:
        if not src.exists():
            raise SystemExit(f"[{name}] missing source: {src}")

    objs = []
    for i, src in enumerate(sources):
        obj = OBJ / f"{name}_{src.stem}_{i}.o"
        print(f"[{name}] compile {src.name}", flush=True)
        objs.append(compile_one(src, obj, incs, defines))

    # A DLL needs only an entry symbol; the loader never calls it for a DLL
    # loaded as a provider, but the link script's ENTRY(_start) requires one.
    objs.insert(0, write_asm(f"{name}_entry.S", ENTRY_STUB))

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

    # --- exports: positional slots per the genuine eabi/estor3.def ----------
    exports = gb.parse_def(mod["def"])
    defined = defined_symbols([str(o) for o in objs])
    traps = [(o, n) for o, n in exports if n not in defined]
    pad = OBJ / f"{name}_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    objs.append(compile_one(pad, OBJ / f"{name}_export_pad.o", incs, defines))
    if traps:
        body = ["/* Generated by genuine/estor/build_estor.py: unimplemented "
                "genuine export slots (pbe.dll typeinfo, ABSENT def entries). */\n"
                ".section .text\n"]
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
    thunk_body = ["/* Generated by genuine/estor/build_estor.py: PE2 import "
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
    script = HERE / "link_dll_estor.ld"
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
    for ordinal, exp in exports:
        if exp not in symbols:
            # Trapped slots got a defining symbol above; anything still missing
            # is a build bug, never silently dropped.
            raise SystemExit(f"[{name}] export {ordinal} {exp!r} -> ELF symbol "
                             f"{exp!r} not found")
        target = symbols[exp][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[{name}] export {ordinal} {exp} outside code")
        targets.append(target)
    export_dir_off = symbols["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit(f"[{name}] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=mod["uid3"]))
    uid1 = KDynamicLibraryUidValue
    struct.pack_into("<4I", blob, 0, uid1, mod["uid2"], mod["uid3"],
                     uid_checksum(uid1, mod["uid2"], mod["uid3"]))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | KImageDll)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96, max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / f"{name.upper()}.DLL"
    out.write_bytes(blob)
    print(f"[{name}] exports={len(targets)} iat={iat_start:#x} -> {out} "
          f"({len(blob)} bytes)", flush=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile sources and report imports/stubs only")
    args = ap.parse_args()

    OBJ.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    build_include_tree()

    providers = provider_tables()
    out = build_module("estor", MODULES["estor"], providers, args.compile_only)
    if out:
        r = run(sys.executable, TOOLS / "e32read.py", out, "--quiet")
        if r.returncode:
            raise SystemExit(f"[estor] e32read rejected {out}")
        print("[estor] e32read: OK", flush=True)
        print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
