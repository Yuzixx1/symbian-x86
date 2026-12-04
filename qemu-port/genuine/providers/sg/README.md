# genuine/providers/sg — the SG.DLL graphics-resource provider

`genuine_build.py`-style build of the genuine graphics-resource client DLL, so
the FBSERV/FBSCLI `sg` import blocks resolve at load time.

| | |
|---|---|
| image | `genuine/build/SG.DLL` (loader key `sg`, `e32load.cpp ResidentLoad`) |
| uid | `0x1000008D 0x102872C5` (`sgresource.mmh`) |
| source | `graphicsresourceimplementation/group/sgresource_sw.mmp`: `sgdriver.cpp`, `sgdrawable.cpp`, `sgimage.cpp` (read-only upstream) |
| api/defs | `graphicsresourceinterface/group/sgresource_lib.mmp` (IMPLIB: UID + API), `eabi/sgresourceu.def` (ordinals 1–14), `graphicsresourceimplementation/eabi/sgextensionu.def` (15–19) |
| imports | EUSER only, 33 PE2 slots |
| exports | 19: 14 `RSg*` implemented, 5 `SgExtension` trapped |
| check | `python3 tools/r1_genuine_sg_provider_test.py` |

## Run

```sh
python3 genuine/providers/sg/build_sg.py          # builds + e32read.py validates
python3 tools/r1_genuine_sg_provider_test.py      # static verification, no QEMU
```

## Decisions worth knowing

- **Ordinals 1–14 are frozen.** FBSERV imports `4,5,9,1,2,6` and FBSCLI imports
  `4,5`, so `sgresourceu.def` must keep its own numbering. The
  `sgextensionu.def` block is appended (15–19) rather than merged, because both
  defs number from `@ 1`.
- **The SgExtension slots are trapped, not stubbed.** Their code
  (`sgextension.cpp`, `sgresource.cpp`) is a KEXT: it includes
  `<kernel/kern_priv.h>` → `<nklib.h>`, absent from this userland include set.
  A trapped slot is `push <ordinal>; jmp E32MissingExportTrap`, which panics
  with the ordinal instead of running unrelated code. `--strict-extension`
  fails the build instead.
- **Exports go through a veneer that runs the static initialisers.**
  `sgdriver.cpp` defines `XSgDriverPls gPls;`, whose constructor is
  `iError = iMutex.CreateLocal()` and which every `RSg*` export uses. The port
  loader only relocates and binds a resident DLL (`e32load.cpp:755`), so
  `link_sg_dll.ld` folds the constructor array into `.data` and each export
  veneer calls `SgRunStaticConstructors()` before jumping to the genuine body.
- **The caller's thread must own a user heap.** Nothing in this provider
  allocates from the heap at load time, but the export bodies do at run time:
  `RSgDriver::Open` calls `RChunk::CreateLocal` + `UserHeap::ChunkHeap`, and the
  `RPointerArray` members of `XSgDriver` allocate through EUSER, which uses the
  *calling* thread's allocator (`Exec::Heap()` → `DThread::iAllocator`).
  `variant/e32load.cpp` E32Run enters an image at `app_main`, not at the genuine
  user-library `RunThread` veneer, so nothing runs `UserHeap::SetupThreadHeap`
  and that allocator stays NULL; each app glue creates it itself
  (`genuine/estart_eshell/glue.cpp:35-44`). A caller without a heap faults on
  its first `new` long before it reaches `sg` — see
  `genuine/fbs/vbe/fbserv_startup.cpp:16`.
- **`imports/inc/pls.h`** is an empty substitute: the genuine `sgdriver.h`
  includes `<pls.h>` for the `__WINS__` arm only, and no `pls.h` exists in this
  source drop.

`kernelhwsrv/` and `upstream-symbian/` are compiled, never edited. `inc/` and
`obj/` are generated.
