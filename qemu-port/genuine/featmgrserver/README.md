# genuine/featmgrserver — FEATMGRSERVER.EXE (real PE2 EXE)

The Feature Manager **server**: the process that answers every
`FeatureManager::FeatureSupported` question that `FEATMGR.DLL` asks.

`genuine/featmgr` build the client half. The client is a pure IPC stub:
`RFeatMgrClient::Connect` does `CreateSession` against `!FeatMgrServer` and, if
that fails, `StartServer` on `Z:\FeatMgrServer.exe`. With no server resident
`FeatureSupported` returns `EFalse` for everything — upstream's fail-closed path.
That is why genuine AvKon pictographs and skins cannot light up without this
image.

This tree adds nothing but build glue. Almost all of the image is upstream source
compiled verbatim.

## Source of truth — all read-only, never written

| MMP | repo path | TARGET |
| --- | --- | --- |
| `group/featmgrserver.mmp` | `upstream-symbian/oss.FCL.sf.os.persistentdata/featuremgmt/featuremgr` | `featmgrserver.exe`, `TARGETTYPE exe`, `UID 0x10205054 0x10205054`, `VENDORID 0x70000001`, `CAPABILITY ProtServ ReadDeviceData`, `LIBRARY efsrv.lib estor.lib euser.lib ecom.lib bafl.lib`, **no deffile** |

Eleven compiled sources, exactly the MMP's `SOURCE` list and nothing else:
`src/serverexe/{featmgrpluginhandler,featmgrsession,featmgrserver,featmgrtimer,featmgrfeatureregistry,featmgrfeatureentry,featmgrpatchdata,burstate,swilistener,featmgrstartup}.cpp`
and `src/shared/featurecmn.cpp`. No source is rewritten, no function is
reimplemented.

Port-owned files (the whole of this directory):

| file | what it is |
| --- | --- |
| `build_featmgrserver.py` | the build |
| `link_exe_featmgrserver.ld` | EXE link layout: code `0x400000`, data `0x500000`, no export pad |
| `port_entry.cpp` | `app_main` → `E32Main`, the port loader's entry (one tail call) |
| `imports/port_shims.cpp` | the freeing `operator delete` family, which EUSER does not export; it frees through genuine `User::Free`, the pair of the `User::AllocZL` the allocator half already uses |
| `tests/test_build_contract.py` | build contract |

## Build

```sh
cd qemu-port
python3 genuine/featmgrserver/build_featmgrserver.py     # -> genuine/build/FEATMGRSERVER.EXE
python3 genuine/featmgrserver/tests/test_build_contract.py
```

`--compile-only` reports the import/stub split without linking. The build is
deterministic: repeated runs produce a byte-identical image
(`sha256 fe1d5d9d…8af9e55`, 22740 bytes).

## Image identity

```
E32 OK: EXE cpu=x86 entry=0x0 code=21684 data=0 bss=128
  uids: 0x1000007a 0x10205054 0x10205054 chk=0x2e8c1c8b
  bases: code=0x00400000 data=0x00500000 heap=4096/1048576 stack=8192
  header: size=156 crc=0x12e9e883 flags=0x22000000 dllrefs=5
```

UID1 `KExecutableImageUidValue` (an EXE — `KImageDll` clear), UID2/UID3 both
`0x10205054` (the MMP's own comment: "Since this is an exe with no alternate
implementations, just use same UID"), x86, PE2 import format, **five** import
blocks (`dllrefs=5`, the MMP's five `LIBRARY` lines). No
`epocstacksize`/`epocheapsize` in the MMP, so the E32 defaults are kept.

Entry offset is `0`: the loader starts at code base, where `.text.start` holds
the port's `_start`, which calls `app_main`, which tail-calls the genuine
`E32Main` from `featmgrstartup.cpp` (160-byte body, calls `CTrapCleanup::New`
and runs `RunServerL` under `TRAP`).

No export directory: the MMP names no deffile, and the kernel loader rejects
exports on a non-DLL image (`kernelhwsrv/kernel/eka/variant/e32load.cpp`).
`codeSize` ends exactly at the IAT.

## Imports — 141 slots, 5 providers, **zero port stubs**

Every undefined symbol resolved against a genuine EABI `.def`, so every slot is a
real PE2 import:

| provider | def | slots |
| --- | --- | --- |
| `euser` | `kernelhwsrv/kernel/eka/bx86gcc/euseru.def` | 113 |
| `efsrv` | `kernelhwsrv/userlibandfileserver/fileserver/eabi/efsrvu.def` | 9 |
| `estor` | `…/persistentstorage/store/eabi/estor3.def` | 12 |
| `ecom` | `…/pluginfw/Framework/eabi/EComu.def` | 3 |
| `bafl` | `…/lowlevellibsandfws/apputils/eabi/BAFLu.DEF` | 4 |

All five provider images are resident in `genuine/build/` (`EFSRV.DLL`,
`ESTOR.DLL`, `ECOM.DLL`, `BAFL.DLL`, plus the prebuilt EUSER), so nothing falls
back to a stub. `obj/featmgrserver_imports.json` is the full slot-by-slot
manifest (symbol, provider, genuine ordinal); the contract test re-derives each
ordinal from the `.def` and checks the IAT words in the image match, in order.

Representative slots: `_ZTV13CPolicyServer` (euser), `_ZN3RFs7ConnectEi` and
`_ZNK3RFs6GetDirERK7TDesC16jjRP4CDir` (efsrv), `_ZN15RFileReadStream4OpenER3RFsRK7TDesC16j`
and `_ZN12RWriteStream7CommitLEv` (estor), `_ZN12REComSession21CreateImplementationLE4TUidl`
and `…ListImplementationsL…` (ecom), `_ZN23CBaBackupSessionWrapper4NewLEv`
(bafl — the MMP's comment "required for MBackupOperationObserver").

## Fail closed — no fabricated feature answers

The registry answers from real data only. `obj/featmgrserver_stubs.json` is
empty, so the image is upstream code plus the two named port-glue files and the
port loader (`user/start.S`, `user/runtime.c`) — there is no port-written feature
logic anywhere in it. The registry's genuine data path is present as real
imports: feature data files via estor's `RFileReadStream`, plugin enumeration via
ecom's `REComSession`, feature data directories via efsrv's `RFs`/`CDir`.

## What this image still needs to actually answer (blockers)

1. **Placement.** `featmgrconfiguration.h` hardcodes `KServerExeDrive "Z:"` and
   `KServerExeName "FeatMgrServer.exe"`, so the client starts
   `Z:\FeatMgrServer.exe`. This build does not place it: staging it is a
   boot-image/ROM step and was explicitly out of scope here (no manifest entry
   was added).
2. **Feature data.** `featmgrfeatureregistry.cpp` reads
   `Z:\private\10205054\features.dat` and enumerates `Z:\private\10205054\feature*`
   for plugins. Without those, the server starts and honestly reports *no
   features* — `FeatureSupported` stays `EFalse`. That is upstream behaviour, not
   a build defect, and nothing here invents a default-say-yes.
3. **Session startup.** The client's `StartServer` path and the port's
   `CreateSession`/`RSessionBase` support must both work for the pair to connect.
   This tree builds and validates the server image; it does not test IPC start-up.

Known and verified-not-a-problem: the port discards `.init_array` (no crt), and
this image's translation units do emit `_GLOBAL__sub_I_*` functions. Disassembly
shows they only write zeroes to `.bss` addresses (`data=0` in the header, so the
loader zero-fills them anyway) and nothing reads
`CFeatMgrPendingRequest::iOffset` at runtime — the constant folds. The discard
therefore changes no behaviour for this image.
