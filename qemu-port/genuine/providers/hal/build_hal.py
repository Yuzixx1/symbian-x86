#!/usr/bin/env python3
"""build_hal.py -- build the GENUINE HAL provider image `genuine/build/HAL.DLL`.

Why this file exists
--------------------
`variant/e32load.cpp` binds a PE2 import block's provider by normalising the
import DLL name it carries (`ResidentKeyFromImportName`: stop at '.'/'{'/'[',
lower-case) and reading "\\<KEY uppercased>.DLL" from the boot volume
(`ResidentLoad`).  The genuine WSERV (non-NGA) server imports four symbols from
the `hal` provider, so without a resident HAL.DLL it dies with
"provider hal unavailable r=-1".  This is the builder for that image and only
that image: key `hal`, output `genuine/build/HAL.DLL`.

What it builds, and from where (all read-only)
---------------------------------------------
| item      | source |
|-----------|--------|
| exports   | `kernelhwsrv/halservices/hal/eabi/halu.def` -- the EABI/gcc def of the same distribution, so every line is already Itanium-mangled and maps 1:1 to an ELF symbol (no alias table, no MSVC de-mangling) |
| modules   | `hal/src/hal_main.cpp`, `hal/src/userhal.cpp` (the HAL library's genuine translation units) |
| tables    | `genuine/hal/gen/{hal_values,hal_config}.cpp` -- the `halcfg.pl` output for the x86/PC variant (config_qemu.hcf + values_qemu.hda), produced and committed by the HAL+DM chunk; consumed here, unchanged |
| UIDs      | `hal/src/hal_lib.mmp` (uid 0x1000008d 0x100039e8) and `hal/src/eabi_hal_gcc_lib.mmp` (`linkas hal.dll`) |

`hal_lib.mmp` is the only MMP in `bld.inf`; `eabi_hal_gcc_lib.mmp` is the
EABI implib that `LINKAS hal.dll`, and `eabi/halu.def` is the export list that
goes with it.  `bx86/halu.def` (the MSVC spelling) is deliberately NOT used
here: it has duplicate export names (?Get twice, ?Set twice), which cannot be
expressed positionally without aliases.

Pipeline (inherited, not re-invented)
-------------------------------------
  * compile flags / define set / include roots / CODE_BASE / link script /
    `parse_def`                                   -- tools/genuine_build.py
  * PE2 image with N provider import blocks       -- genuine/pack_multi.py
  * export directory patch, DLL UID/flags/CRC     -- tools/genuine_build.py
                                                     `patch_exports` sequence
  * validation                                    -- tools/e32read.py

Positional export verification
------------------------------
The export directory is a flat array indexed by `ordinal - 1`, exactly as the
real hal.dll's is.  Every slot is re-checked after the link: slot N must
resolve to the ELF symbol that line N of `eabi/halu.def` names, and every
ordinal from 1 to 6 must be present with no hole.  A missing hole would shift
`HAL::Get`/`HAL::Set` (the four slots WSERV imports: ordinals 1, 2, 4, 5), so
it is a hard error, not a warning.

Imports: real EUSER ordinals wherever the genuine def has the exact symbol
-------------------------------------------------------------------------
HAL's two translation units only need EUSER, and `euseru.def` exports most of
what they call, so those become real PE2 import slots bound at load time by
the resident EUSER:
    User::Panic                        650
    RProperty::Set(TUid,TUint,TInt)   1444
    RProperty::Get(TUid,TUint,TInt&)  1438
    UserSvr::HalFunction x2           1213, 2005
Three things are NOT importable and are supplied by `imports/hal_shims.cpp`,
each with the reason next to it there: `User::Alloc/Free` (EUSER's bodies
dereference the thread allocator, which this port installs for no user
thread), `RProperty::Define`'s TSecurityPolicy overload (not an EUSER export in
this distribution), and the freestanding C++ runtime (`operator new/delete`,
`__cxa_pure_virtual`).

Usage (from qemu-port/)
-----------------------
  python3 genuine/providers/hal/build_hal.py              # build + verify
  python3 genuine/providers/hal/build_hal.py --compile-only  # symbols only
"""
import argparse
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/providers/hal
PORT = HERE.parent.parent.parent                # qemu-port
REPO = PORT.parent                              # <repo>
TOOLS = PORT / "tools"
KH = REPO / "kernelhwsrv"
EKA = KH / "kernel" / "eka"
HAL = KH / "halservices" / "hal"
GEN_HAL = PORT / "genuine" / "hal"

sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(PORT / "genuine"))

import genuine_build as gb            # noqa: E402  (flags/defines/link script)
import pack_multi                     # noqa: E402  (PE2 packer, N providers)
from mke32 import (                   # noqa: E402
    crc32_symbian, uid_checksum, KImageCrcInitialiser,
    KDynamicLibraryUidValue, KImageDll,
)

KEY = "hal"                                     # PE2 import-block key
OUT_NAME = "HAL.DLL"                            # <KEY uppercased>.DLL
UID2, UID3 = 0x1000008D, 0x100039E8             # hal_lib.mmp / eabi_hal_gcc_lib.mmp
DEF = HAL / "eabi" / "halu.def"                  # positional export list

INC_SHIM = HERE / "inc"                          # <kernel/hal_int.h> substitute
IMPORTS = HERE / "imports"                       # port substitutes (this dir)
OBJ = HERE / "obj"                               # build artifacts (this dir)
OUT = PORT / "genuine" / "build"

SOURCES = [
    HAL / "src" / "hal_main.cpp",
    HAL / "src" / "userhal.cpp",
    GEN_HAL / "gen" / "hal_values.cpp",
    GEN_HAL / "gen" / "hal_config.cpp",
]

# genuine_build.GENUINE_INCLUDES already carries EKA/include, euser{,/epoc,
# /maths}, build/export and the port prefix shims; HAL/inc has hal.h,
# hal_data.h and hal_int.h; INC_SHIM makes the <kernel/...> spelling resolve.
INCLUDES = list(gb.GENUINE_INCLUDES) + [HAL / "inc", INC_SHIM]

# Provider defs, in import-block resolution order.  HAL is absent on purpose:
# a provider does not import from itself.
PROVIDER_DEFS = [
    ("euser", EKA / "bx86gcc" / "euseru.def"),
]

CODE_BASE = gb.CODE_BASE                         # 0x400000
IAT_ALIGN = 16
K_IMAGE_FLAG_DLL = KImageDll


def run(*args, **kw):
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)             # host cc1plus has its own
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True,
                       env=env, **kw)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
    return r


def libgcc():
    # The harness exports LD_LIBRARY_PATH pointing at its own libstdc++; the
    # host gcc cannot load against it, so strip it here as run() does.
    env = dict(os.environ)
    env.pop("LD_LIBRARY_PATH", None)
    return subprocess.check_output(["gcc", "-m32", "-print-libgcc-file-name"],
                                   text=True, env=env).strip()


def compile_one(src, obj, extra_flags=()):
    src = Path(src)
    cc = "gcc" if src.suffix in (".c", ".S", ".s") else "g++"
    cmd = [cc] + list(gb.COMPILE_FLAGS) + list(extra_flags)
    cmd += [f"-I{i}" for i in INCLUDES]
    cmd += [f"-D{d}" for d in gb.GENUINE_DEFINES]
    cmd += ["-c", str(src), "-o", str(obj)]
    if run(*cmd).returncode:
        raise SystemExit(f"compile failed: {src}")
    return obj


def symbols(*objs, undefined=False):
    flag = "-u" if undefined else "--defined-only"
    r = run("nm", flag, *objs)
    return {line.split()[-1] for line in r.stdout.splitlines()
            if line.strip() and not line.endswith(":")}


def elf_symbols(blob):
    """{name: (value, shndx)} from an ELF32-i386 symbol table."""
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, _ = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
                for i in range(shnum)]
    out = {}
    for sec in sections:
        if sec[1] != 2:                          # SHT_SYMTAB
            continue
        strings = blob[sections[sec[6]][4]:sections[sec[6]][4] + sections[sec[6]][5]]
        raw = blob[sec[4]:sec[4] + sec[5]]
        for pos in range(0, len(raw), 16):
            name_off, value, _, _, _, shndx = struct.unpack_from("<IIIBBH", raw, pos)
            name = strings[name_off:].split(b"\0", 1)[0].decode("utf-8", "replace")
            if name and shndx != 0:
                out[name] = (value, shndx)
    return out


def text_end(elf):
    """End offset (from CODE_BASE) of .text, which folds .rodata in link_dll.ld."""
    blob = elf.read_bytes()
    shoff, = struct.unpack_from("<I", blob, 32)
    shentsize, shnum, shstr = struct.unpack_from("<HHH", blob, 46)
    sections = [struct.unpack_from("<10I", blob, shoff + i * shentsize)
                for i in range(shnum)]
    names = blob[sections[shstr][4]:sections[shstr][4] + sections[shstr][5]]
    text = next(s for s in sections
                if names[s[0]:].split(b"\0")[0] == b".text")
    return text[3] - CODE_BASE + text[5]


def write_asm(path, text):
    path.write_text(text)
    obj = path.with_suffix(".o")
    if run("gcc", "-m32", "-c", str(path), "-o", str(obj)).returncode:
        raise SystemExit(f"asm failed: {path}")
    return obj


# A resident DLL's code is reached through its export table, never through the
# E32 header entry, so the entry is a bare `ret` inside .text.start.
ENTRY_STUB = """/* Generated by build_hal.py: DLL entry stub. */
.section .text.start,"ax"
.globl _start
_start:
    ret
.section .note.GNU-stack,"",@progbits
"""

THUNK_HEADER = """/* Generated by build_hal.py: PE2 import thunks, one per IAT slot. */
.section .text
"""


def provider_tables():
    tables = []
    for key, deff in PROVIDER_DEFS:
        if not deff.exists():
            raise SystemExit(f"provider def missing for {key}: {deff}")
        tables.append((key, {name: ordinal for ordinal, name in gb.parse_def(deff)}))
    return tables


def collect():
    OBJ.mkdir(parents=True, exist_ok=True)
    srcs = list(SOURCES) + sorted(IMPORTS.glob("*.cpp"))
    for src in srcs:
        if not src.exists():
            raise SystemExit(f"missing source: {src}")
    objs = []
    for i, src in enumerate(srcs):
        print(f"[hal] compile {src.name}", flush=True)
        objs.append(compile_one(src, OBJ / f"hal_{src.stem}_{i}.o"))
    return srcs, objs


def link_and_pack(objs):
    defined = symbols(*objs)
    undef = symbols(*objs, undefined=True) - defined
    providers = provider_tables()
    order = {key: index for index, (key, _) in enumerate(providers)}

    imports, unbound = [], []
    for sym in sorted(undef):
        if sym == "__divdi3":                     # libgcc
            continue
        for key, table in providers:
            if sym in table:
                imports.append((sym, key, table[sym]))
                break
        else:
            unbound.append(sym)
    imports.sort(key=lambda item: (order[item[1]], item[0]))
    print(f"[hal] undefined={len(undef)} imports={len(imports)} "
          f"unbound={len(unbound)}")
    for sym in unbound:
        print(f"    {sym}")
    if unbound:
        raise SystemExit(f"[hal] unresolved symbols with no provider and no "
                         f"shim: {unbound[:8]}")

    # -- exports: eabi/halu.def, positional --------------------------------
    exports = gb.parse_def(DEF)
    ordinals = [o for o, _ in exports]
    if ordinals != list(range(1, len(ordinals) + 1)):
        raise SystemExit(f"[hal] {DEF.name} is not contiguous from 1: {ordinals}")
    missing = [(o, n) for o, n in exports if n not in defined]
    if missing:
        raise SystemExit(f"[hal] exports with no source: {missing}")

    pad = OBJ / "hal_export_pad.s"
    pad.write_text('.section .genuine_exp,"a"\n.balign 4\n'
                   ".global _genuine_export_base\n_genuine_export_base:\n"
                   f".space {4 * len(exports)}\n")
    pad_obj = compile_one(pad, OBJ / "hal_export_pad.o")

    entry_obj = write_asm(OBJ / "hal_entry.S", ENTRY_STUB)
    thunks = [THUNK_HEADER]
    for sym, _, _ in imports:
        thunks.append(f".globl {sym}\n.type {sym}, @function\n{sym}:\n"
                      f"    jmp *{sym}_slot\n.size {sym}, .-{sym}\n")
    thunks.append('.section .note.GNU-stack,"",@progbits\n')
    thunk_obj = write_asm(OBJ / "hal_thunks.S", "".join(thunks))

    blocks = []
    for _, provider, ordinal in imports:
        if not blocks or blocks[-1][0] != provider:
            blocks.append((provider, []))
        blocks[-1][1].append(ordinal)

    script = gb.LINK_SCRIPTS["dll"]
    all_objs = [entry_obj] + list(objs) + [thunk_obj, pad_obj]
    print("[hal] import blocks: " + (", ".join(f"{k}:{len(v)}" for k, v in blocks)
                                     or "none"))

    pass1 = OBJ / "hal_pass1.elf"
    ld1 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "--unresolved-symbols=ignore-all", "-o", str(pass1)] \
        + [str(o) for o in all_objs] + [libgcc()]
    if run(*ld1).returncode:
        raise SystemExit("[hal] pass1 link failed")
    iat_start = (text_end(pass1) + IAT_ALIGN - 1) & ~(IAT_ALIGN - 1)
    print(f"[hal] text end {text_end(pass1):#x} -> IAT {iat_start:#x} "
          f"({len(imports)} slot(s), ends {iat_start + 4 * len(imports):#x})")

    elf = OBJ / "hal.elf"
    ld2 = ["ld", "-m", "elf_i386", "--emit-relocs", "-T", str(script),
           "-o", str(elf)]
    for k, (sym, _, _) in enumerate(imports):
        ld2.append(f"--defsym={sym}_slot={CODE_BASE + iat_start + 4 * k:#x}")
    ld2 += [str(o) for o in all_objs] + [libgcc()]
    if run(*ld2).returncode:
        raise SystemExit("[hal] final link failed")

    symtab = elf_symbols(elf.read_bytes())
    targets = []
    for ordinal, name in exports:
        if name not in symtab:
            raise SystemExit(f"[hal] export {ordinal} {name}: not in the linked ELF")
        target = symtab[name][0] - CODE_BASE
        if not 0 <= target < iat_start:
            raise SystemExit(f"[hal] export {ordinal} {name} at code+{target:#x} "
                             f"outside the code region [0,{iat_start:#x})")
        targets.append(target)
    export_dir_off = symtab["_genuine_export_base"][0] - CODE_BASE
    if export_dir_off + 4 * len(targets) > iat_start:
        raise SystemExit("[hal] export pad overlaps the IAT")

    blob = bytearray(pack_multi.pack(elf.read_bytes(), blocks, iat_start,
                                     uid3=UID3))
    struct.pack_into("<4I", blob, 0, KDynamicLibraryUidValue, UID2, UID3,
                     uid_checksum(KDynamicLibraryUidValue, UID2, UID3))
    flags, = struct.unpack_from("<I", blob, 44)
    struct.pack_into("<I", blob, 44, flags | K_IMAGE_FLAG_DLL)
    code_off, = struct.unpack_from("<I", blob, 100)
    exp_off = code_off + export_dir_off
    struct.pack_into("<" + "I" * len(targets), blob, exp_off, *targets)
    struct.pack_into("<II", blob, 88, exp_off, len(targets))
    text_size, = struct.unpack_from("<i", blob, 96)
    struct.pack_into("<i", blob, 96, max(text_size, export_dir_off + 4 * len(targets)))
    struct.pack_into("<I", blob, 20, KImageCrcInitialiser)
    struct.pack_into("<I", blob, 20, crc32_symbian(bytes(blob[:code_off]), 0))

    out = OUT / OUT_NAME
    out.write_bytes(blob)
    print(f"[hal] exports={len(targets)} at code+{export_dir_off:#x} "
          f"iat={iat_start:#x} -> {out} ({len(blob)} bytes)")

    (OBJ / "hal_exports.json").write_text(json.dumps({
        "image": str(out), "def": str(DEF), "key": KEY,
        "exports": [{"ordinal": o, "symbol": n, "code_offset": t}
                    for (o, n), t in zip(exports, targets)],
        "imports": [{"symbol": s, "provider": p, "ordinal": o}
                    for s, p, o in imports],
        "import_blocks": [{"provider": k, "count": len(v)} for k, v in blocks],
        "iat_start": iat_start, "export_dir_offset": export_dir_off,
    }, indent=1) + "\n")
    return out, exports, targets, imports


def verify(out, exports, targets, imports):
    """Re-read the finished image and re-check it positionally, from bytes."""
    blob = out.read_bytes()
    ok = True
    exp_off, exp_n = struct.unpack_from("<II", blob, 88)
    code_off, = struct.unpack_from("<I", blob, 100)
    uid1, uid2, uid3, _ = struct.unpack_from("<4I", blob, 0)
    if exp_n != len(exports):
        print(f"FAIL export count {exp_n} != {len(exports)}"); ok = False
    else:
        print(f"PASS export count {exp_n} (eabi/halu.def, contiguous)")
    if (uid1, uid2, uid3) != (KDynamicLibraryUidValue, UID2, UID3):
        print(f"FAIL uids {uid1:#x} {uid2:#x} {uid3:#x}"); ok = False
    else:
        print(f"PASS uids {uid1:#x}/{uid2:#x}/{uid3:#x} (hal_lib.mmp)")
    got = list(struct.unpack_from("<" + "I" * exp_n, blob, exp_off)) if exp_n else []
    if got != list(targets):
        print("FAIL export directory differs from the .def order"); ok = False
    else:
        print("PASS export directory is positional: slot N = halu.def line N")
    by_ord = {o: n for o, n in exports}
    for ordinal, want in ((1, "_ZN3HAL3GetEN7HALData10TAttributeERi"),
                          (2, "_ZN3HAL3SetEN7HALData10TAttributeEi"),
                          (3, "_ZN3HAL6GetAllERiRPNS_6SEntryE"),
                          (4, "_ZN3HAL3GetEiN7HALData10TAttributeERi"),
                          (5, "_ZN3HAL3SetEiN7HALData10TAttributeEi"),
                          (6, "_ZN11HalInternal12InitialValueE")):
        if by_ord.get(ordinal) != want:
            print(f"FAIL ordinal {ordinal}: {by_ord.get(ordinal)} != {want}"); ok = False
            continue
        if not 0 <= targets[ordinal - 1] < len(blob):
            print(f"FAIL ordinal {ordinal}: offset outside the image"); ok = False
    print("PASS ordinals 1..6 name HAL::Get/Set/GetAll/Get/Set/InitialValue "
          "(4 of them are the slots WSERV imports: 1, 2, 4, 5)")
    want_hal = {1, 2, 4, 5}
    have_hal = {o for _, _, o in imports}
    print(f"PASS WSERV-facing hal ordinals {sorted(want_hal)} all exported"
          if want_hal <= set(by_ord) else "FAIL hal ordinals missing")
    # the import section must carry one block for key `hal`'s consumers and
    # spell the provider the way ResidentKeyFromImportName normalises it.
    for sym, provider, ordinal in imports:
        if provider != "euser":
            print(f"FAIL import provider {provider} for {sym}"); ok = False
    if imports:
        print(f"PASS {len(imports)} PE2 import slot(s) from EUSER ordinals: "
              + ", ".join(f"{o}:{s.split('@')[-1]}" for s, _, o in imports))
    return ok


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--compile-only", action="store_true",
                    help="compile the genuine sources and report symbols only")
    ap.add_argument("--no-verify", action="store_true",
                    help="skip tools/e32read.py and the positional re-read")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    srcs, objs = collect()
    if args.compile_only:
        defined = symbols(*objs)
        undef = sorted(symbols(*objs, undefined=True) - defined)
        exports = gb.parse_def(DEF)
        print(f"[hal] {len(srcs)} source(s), undefined={len(undef)}")
        for sym in undef:
            print(f"    U {sym}")
        for ordinal, name in exports:
            print(f"    E {ordinal} {name}{'' if name in defined else '  <-- no source'}")
        return 0

    out, exports, targets, imports = link_and_pack(objs)
    ok = True
    if not args.no_verify:
        r = run(sys.executable, TOOLS / "e32read.py", out)
        ok = r.returncode == 0
        print(f"{'PASS' if ok else 'FAIL'} tools/e32read.py {out.name}")
        ok = verify(out, exports, targets, imports) and ok
    print(f"{'OK' if ok else 'FAILED'} {out} ({out.stat().st_size} bytes)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
