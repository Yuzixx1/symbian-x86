# ELOCAL.FSY — genuine FAT16 local file system

`build_elocal_fsy.py` builds **ELOCAL.FSY**, the on-target FAT16 file-system DLL
that ESTART mounts local drives with (`estart.cpp:1527` `DetectELocal` →
FSY `"elocal"`, extension `"fat"`), from the unmodified `kernelhwsrv/` sources.
The port's boot volume is written by `tools/mkfat.py`, a FAT16 writer, so this
is the file system the volume actually needs — `EFAT32.FSY` (FAT32) cannot
mount it.

Output: `genuine/fsy/build/ELOCAL.FSY` (264,956 bytes,
`sha256 28e8d536…2fd56fed`). `kernelhwsrv/` is read-only; nothing outside
`genuine/fsy/` is written.

```
E32 OK: DLL cpu=x86 entry=0x0 code=263084 data=0 bss=0
  uids: 0x10000079 0x00000000 0x100000d6 chk=0x166bb2ff
  bases: code=0x00400000 data=0x00500000 heap=4096/1048576 stack=8192
  header: size=156 crc=0x00805ce3 flags=0x22000001 dllrefs=4
```

The header also carries the MMP's SID `{ 0x100000d6, 0x70000001, 0xb07 }` —
secure id = UID3, `VENDORID`, and the capability mask of
`group/f32caps.mmh`'s `CAPABILITY TCB ProtServ DiskAdmin AllFiles PowerMgmt
CommDD`, with bit numbers taken from `e32capability.h`. Genuine `EUSER.DLL` uses
the same three-word layout (`0x100039e5 / 0x70000001 / 0xfffff`).

## Build and test

```sh
cd qemu-port
python3 genuine/fsy/build_elocal_fsy.py                 # -> genuine/fsy/build/ELOCAL.FSY
python3 genuine/fsy/build_elocal_fsy.py --compile-only   # compile + classify imports only
python3 genuine/fsy/tests/test_build_contract.py         # rebuilds, then asserts the contract
```

The build removes an inherited `LD_LIBRARY_PATH` before invoking the toolchain:
this machine's shell exports a harness libstdc++ that makes host gcc fail with
`GLIBCXX_3.4.32 not found`.

## Where it comes from (exact source paths)

| what | path |
| --- | --- |
| MMP (source of truth) | `kernelhwsrv/userlibandfileserver/fileserver/sfat/elocal.mmp` |
| the 22 compiled sources | `kernelhwsrv/userlibandfileserver/fileserver/sfat/*.cpp` |
| FAT16 block/dir layer | `…/sfat/inc/sl_std.h`, `sl_std.inl`, `sl_bpb.h`, `sl_scandrv.h`, `fat_table.h` |
| FSY ABI headers | `…/fileserver/inc/f32fsys.h`, `f32file.h`, `f32ver.h`, `common.h` |
| exports ordinal 1 | `…/sfat/sl_main.cpp:39` `EXPORT_C CFileSystem* CreateFileSystem()` |
| WINS branch (**not** used) | `…/sfat/elocal.mmp` `#if defined(WINS)` → `swins/elocal.cpp` |

`elocal.mmp`'s WINS branch compiles `swins/elocal.cpp`, which is the Windows
emulator port (`CreateFile`/`ReadFile` on the host) and not a file system. The
non-WINS branch is the on-target FAT16 FSY, and that is what this builds: the
compiled `SOURCE` list is parsed straight out of the MMP by the contract test and
compared with the build's list, so no source can be added, dropped or swapped
without the test failing.

The define set, preinclude and SDK include order are imported from
`genuine/f32_efsrv_build.py` (the component's existing genuine build) instead of
being copied, so the F32 family cannot drift apart. `sfat32/` and `swins/` include
dirs are deliberately kept off the path — both components ship an `sl_std.h`.

## Exports — one positional ordinal, real code

An FSY image's whole ABI is ordinal 1: the file server calls it and expects a
`CFileSystem*`. `sfat` has exactly one `EXPORT_C` (`sl_main.cpp:39`), which
returns `CFatFileSystem::New()`.

| ord | symbol | target | body |
| --- | --- | --- | --- |
| 1 | `CreateFileSystem` | `code+0x3887` | tail call into genuine `CFatFileSystem::New()` |

The contract test re-derives that offset from the linked ELF's symbol table (not
from the build's own report), asserts `CFatFileSystem::NewEv` is linked in, and
asserts the ordinal-1 body is not a `ret`/`ret 0` placeholder.

## Imports — 4 genuine PE2 provider blocks, 235 slots

The MMP's `LIBRARY` line is `efsrv.lib euser.lib efile.lib` (+ `hal.lib` in the
non-WINS branch). Each library is the import table of one genuine image, so each
becomes one PE2 import block, and every slot is that symbol's ordinal in the
genuine EABI `.def`:

| provider | genuine `.def` | slots | ordinals | resident image today |
| --- | --- | --- | --- | --- |
| `euser` | `kernel/eka/bx86gcc/euseru.def` | 166 | 46..2196 | `EUSER.DLL`, 2503 exports — **OK** |
| `efile` | `fileserver/eabi/efileu.def` | 63 | 1..309 | `!FileServer` — **0 exports today** (see blockers) |
| `hal` | `halservices/hal/eabi/halu.def` | 1 | 1 | `genuine/build/HAL.DLL`, 6 exports — **OK** |
| `efsrv` | `fileserver/eabi/efsrvu.def` | 5 | 1..349 | `genuine/build/EFSRV.DLL`, 421 exports — **OK** |

The `efile` block is what makes this a file system rather than a stub: `sfat`'s
`CFatMountCB` derives from the host's `CLocDrvMountCB` (`sfat/inc/sl_std.h:446`),
and the FSY builds its files, dirs, format objects and mounts on the file
server's `CFileSystem` / `CMountCB` / `CFileCB` / `CDirCB` / `CFormatCB`, its
`TDrive`, `F32Properties`, code-page and cache clients, and its local-drive
mapping helpers (`GetLocalDrive`, `GetFatUtilityFunctions`,
`GetLocalDriveNumber`, `IsValidLocalDriveMapping`, …).

`efsrv` covers `FileNamesIdentical` (`sl_mnt.cpp:1016`), `TBlockMapEntry`
(`sl_mnt.cpp:4042`), `RFs::GetSystemDriveChar` (`sl_fsy.cpp:115`,
`sl_mnt.cpp:3805`); `hal` covers `HAL::Get(HAL::EMaxRAMDriveSize, …)`
(`sl_mnt.cpp:674,3402`). `hal`'s ordinal 1 is `HAL::Get(TAttribute, int&)` in
both the EABI and the MSVC `.def`, so it is the one ordinal the two disagreeing
tables agree on — and it is the only one the FSY uses. The EABI `.def` (not the
MSVC one) is the source, matching `genuine/providers/build_providers.py`, which
builds the resident `HAL.DLL` from the same file.

## Fail closed

Nothing in this image pretends to work:

- A symbol that no genuine `.def` exports **stops the build** (there is no
  `stubs.S`; `genuine/efat32` ret-0-stubbed 70 such symbols for `EFAT32.FSY`).
  Only `__divdi3` comes from libgcc, and the linked ELF has no undefined symbol.
- A symbol exported by more than one `.def` also stops the build unless it is
  listed in `AMBIGUOUS` with a chosen provider. Today the only def overlap is
  four `RFs` proxy-drive methods, unused by FAT16, so the table is empty.
- The one piece of non-upstream code, `port_glue.cpp`, only gives the global
  `new[]`/`delete[]` a definition (Symbian defines them inline on `CBase` only).
  It calls genuine `User::Alloc` / `User::Free` — EUSER ordinals 646/644 — so
  out-of-memory returns NULL and reaches the genuine handling; there is no
  private heap and no fake pointer. `memcpy`/`memset`/`memclr`/`memcompare` and
  `__cxa_pure_virtual` are genuine EUSER exports (1953/1955/1951/1952/2196), so
  they are real imports, not local copies.
- `start.S` is the DLL entry (`E32Dll` → `KErrNone`); the image is never a
  process.

## Blockers (owned elsewhere — reported, not worked around)

1. **`provider efile unavailable`.** `variant/e32load.cpp` resolves an import
   block by name to `\<KEY>.DLL` on the boot volume. `EFILE.E32` is an EXE
   (uid1 `0x1000007a`) with `exp_count = 0`, so the 63 `efile` ordinals this FSY
   needs have no provider: the loader will reject the image with a named error
   (fail closed, not garbage). The fix belongs to the EFILE/loader owners —
   publish the `!FileServer` as an image carrying `eabi/efileu.def`'s 326-entry
   export table under a name the loader resolves to `\EFILE.DLL`, or teach the
   loader to serve a block from the running host image. Once that exists, these
   ordinals are already exactly right; nothing here needs to change.
2. **Ring-3 DLL loading** (`docs/S60_FAT_PATHS.md:153`: `EFILE cannot load
   elocal.fsy without ring-3 DLL loading`) — the same owner. This chunk produces
   the image; it does not load it.
3. **`HAL.DLL` / `EFSRV.DLL` must be resident.** Both exist in `genuine/build/`
   with the export counts in the table above, but staging is the disk-layout
   owner's file, not this directory's.
4. **Not staged.** This chunk writes only `genuine/fsy/build/ELOCAL.FSY` (and
   `obj/`). `variant/e32load.cpp`, `Makefile`, the disk layout and
   `genuine/build/` are other agents' files. To stage it, the owner copies it
   next to the other FSY/DLL images on the boot volume.
5. **Not run in QEMU** (out of scope for this chunk). Validation is static:
   `tools/e32read.py` plus the contract test. Whether the guest mounts C: is
   unproven here.

## Build contract test

`tests/test_build_contract.py` re-derives everything from the original
artifacts: `e32read` acceptance; UID1/UID2/UID3 against `elocal.mmp`'s
`UID 0 0x100000d6`, recomputed UID checksum and header CRC; the SID against the
MMP's `VENDORID` and `f32caps.mmh` capability list; flags
`0x22000001` (V header + PE2 + `KImageDll`); CPU x86; `dllrefs == 4` == the
MMP's provider count; the export directory is one positional ordinal whose
target equals the ELF address of `CreateFileSystem`, whose body is not a stub and
which links `CFatFileSystem::NewEv`; the import blocks name the four providers in
IAT order with the spellings the loader normalises (`euser{000a0000}[100039e5].dll`,
`efile.dll`, `hal.dll`, `efsrv.dll`), 235 slots summing to the IAT, and **every
IAT word equal to that symbol's ordinal re-parsed from the genuine `.def`**; that
each block's highest ordinal is within the resident image's export count
(`EUSER.DLL` 2503, `HAL.DLL` 6, `EFSRV.DLL` 421) and that the only unserved block
is `efile` (the `NOTE` line quantifies blocker 1: 63 slots up to ordinal 309 vs
`EFILE.E32`'s 0 exports) — so the test fails if any *other* provider regresses;
no symbol both imported and exported; only libgcc bypassing the defs; no
`stubs.S`; no undefined symbol left in the ELF; the compiled source list equal to
the MMP's `SOURCE` list in MMP order; the include path covering the MMP's
`USERINCLUDE` set and containing neither `sfat32` nor `swins`; and no
WINS-branch object in the image.

Last run: **38/38 PASS** (`python3 genuine/fsy/tests/test_build_contract.py`,
exit 0).
