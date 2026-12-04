# WSGRAPHICDRAWER.DLL provider (key `wsgraphicdrawer`)

The genuine graphic-drawer library the classic window server links
(`wsgraphicdrawer.lib`). `variant/e32load.cpp` resolves a PE2 import block by
normalising the DLL name it carries (`ResidentKeyFromImportName`: stop at
`.`/`{`/`[`, lower-case) and reading `\ <KEY uppercased>.DLL` from the boot
volume, so WSERV's block `wsgraphicdrawer.dll` needs
`genuine/build/WSGRAPHICDRAWER.DLL` — the file `build_wsgd.py` produces.

## Inputs (read-only)

| input | role |
| --- | --- |
| `windowserver/group/wsgraphicdrawer_nonnga.mmp` | `TARGET wsgraphicdrawer.dll` (WINS/non-GCE), `TARGETTYPE dll`, UID `0x1000008D 0x10281920`, `SOURCEPATH ../nonnga/graphicdrawer` (7 sources), `LIBRARY euser ecom bitgdi estor` |
| `windowserver/group/wsgraphicdrawerlib.mmp` | same UID/`DEFFILE`, `TARGETTYPE implib`: the client import library, i.e. the same export set seen by clients |
| `windowserver/group/wsgraphicdrawer_switch.mmp` | WINS + `SYMBIAN_BUILD_GCE` only: a thin forwarding `wsgraphicdrawer.dll` built from `wins_switching/wsgraphicdrawerswitch.cpp`. **Not built here** — it forwards through the emulator's DLL switch table; this port's WSERV links the classic export set |
| `windowserver/nonnga/graphicdrawer/*.cpp` | the unit: `graphicdrawer`, `graphicdrawerarray`, `graphicdrawerfactory`, `graphicdrawerenvironment`, `graphicmsgbuf`, `wsplugin`, `wsrenderstage` |
| `windowserver/eabi/GRAPHICDRAWERU.DEF` | the export map: 105 EABI/Itanium slots, in ordinal order |

The MMP `DEFFILE GRAPHICDRAWER.DEF` is the SDK/platform copy and is **not** in
the tree, so the export order comes from `eabi/GRAPHICDRAWERU.DEF`
(`docs/GUI_BUILD_PATH_AUDIT.md`: the build must supply its own export maps from
the `U` defs). E32 export tables are ordinal-by-position with no name table, so
the `.def` line order *is* the ABI.

### The other two `.def` files are not this provider's export map

* `eabi/wsgdcovu.def` — 8 exports, all `CWsGdCoverage`: `wsgdcov.dll`,
  UID `0x10281E20`, `group/wsgdcov.mmp`, source `test/t_gdcoverage/wsgdcov.cpp`.
  A client-side coverage helper, a different DLL.
* `bwins/WsGraphicDrawerSwitchU.def` — 84 `call_vector_N` slots: the WINS switch
  DLL's forwarding indices, ordered by `bwins/GRAPHICDRAWERU.DEF` (MSVC
  mangling). Mapped onto an EABI image, **0 of WSERV's 29 ordinals** would mean
  the same function (e.g. `@58` is `TWservCrEvent::TWservCrEvent(unsigned long,
  unsigned long)` in EABI and `TWservCrEvent::DrawingRegion() const` in bwins).
  `build_wsgd.py --verify-defs` and `tools/r1_genuine_wsgd_provider_test.py`
  both state this.

## Substitutes kept in this directory

Nothing outside `genuine/providers/wsgd/` is edited, and the upstream sources
are compiled unmodified:

* `imports/port_shims.cpp` — arena `User::Alloc`/`Free`, `operator new/delete`
  (EUSER exports neither; the port kernel installs no thread allocator) and
  `E32MissingExportTrap` for trapped slots.
* `imports/ecom_shims.cpp` + `imports/inc/ecom.h` — ECOM is one of the libraries
  the MMP names but has no source or `.def` here. `CreateImplementationL`
  returns NULL, which is the contract `WsGraphicDrawer::CreateLC` checks with
  `User::LeaveIfNull`, so a drawer request becomes a genuine `KErrNotFound`
  leave. The header is force-included because the upstream files never include
  `<ecom.h>`.
* `imports/inc/{fntstore,openfont,linkedfonts,babitflags,s32std,s32strm,s32mem}.h`
  — verbatim copies of the substitute headers the other genuine graphics chunks
  ship (`genuine/gdi/imports/inc`, `genuine/wserv/imports/inc`), so every image in
  this port compiles against one declaration set. FNTSTR/BAFL/ESTOR are closed
  libraries absent from the tree.
* `imports/inc/icl/imagedata.h` — ICL is absent; `W32STDGRAPHIC.H` includes it
  unconditionally and needs `TFrameInfo` complete.

Link result: 33 EUSER import slots, one PE2 block, no other provider — the unit
uses no bitgdi/gdi entry point even though the MMP links those libraries.

## Export slots with no source: only the typeinfo

With `-fno-rtti` (this port's flag set, see `tools/genuine_build.py`) gcc emits
the four `_ZTV*` vtables the `.def` exports (virtual dispatch needs them) but no
`_ZTI*` typeinfo for the four classes at ordinals **49, 50, 99, 100**. Those
slots are kept — dropping one would shift every later ordinal — and filled with
`push <ordinal>; jmp E32MissingExportTrap`, so a caller panics with the ordinal
it asked for. `obj/wsgraphicdrawer_traps.json` records them. None of WSERV's 29
imported ordinals is a trapped slot.

## Validate

```
python3 genuine/providers/wsgd/build_wsgd.py               # build + e32read
python3 genuine/providers/wsgd/build_wsgd.py --verify-defs # export-map proof
python3 tools/r1_genuine_wsgd_provider_test.py             # gate (19 PASS)
```

`tools/r1_genuine_wsgd_provider_test.py` rebuilds, re-derives every export target
from `obj/wsgraphicdrawer.elf` (so the table is proven positional, not just
present), reads WSERV.E32's PE2 blocks and proves all 29 ordinals land on real
code, and checks the loader's resident limits.

## Blocker (chunk 1, not this directory)

`variant/e32load.cpp`'s `ResidentLoad` builds `"\WSGRAPHICDRAWER.DLL"` into
`char path[KPortDllNameMax + 2]` with `KPortDllNameMax = 16` (line ~694) and
copies key characters while `n < KPortDllNameMax - 4`, i.e. only **11** of this
key's 15. `ResidentLoad` therefore returns `KErrArgument` and WSERV would log
`provider wsgraphicdrawer unavailable r=-6`. `KPortDllNameMax >= 20` fixes both
the path buffer (19 chars + NUL) and the copy bound; `KE32DllKeyLen = 16` already
fits the 15-character key. The gate reports this as BLOCKED (exit 2), not as a
failure of this provider.

Runtime honesty: nothing here has been booted — `FBSERV`/WSERV boot order, the
screen driver and QEMU are out of scope for this chunk, as is
`docs/GUI_BUILD_PATH_AUDIT.md` blocker E (VBE-LFB screen adaptation).
