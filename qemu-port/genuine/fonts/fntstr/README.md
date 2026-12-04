# genuine/fonts/fntstr -- the GENUINE FNTSTR.DLL (font store)

Builds the real Symbian font store as a PE2 E32 DLL:

    python3 genuine/fonts/fntstr/build_fntstr.py        # from qemu-port/
    python3 tools/r1_genuine_fntstr_test.py             # end-to-end validation

Source (READ-ONLY): `upstream-symbian/oss.FCL.sf.os.textandloc/
fontservices/fontstore`, exactly the files FNTSTORE.MMP names:

  FNTSTORE.MMP: FNTBODY.CPP FNTSTORE.CPP FNTUTIL.CPP OPENFONT.CPP
                ShaperCache.CPP linkedfonts.cpp patchableconstants.cpp
  target fntstr.dll, UID 0x1000008D/0x10003B1A, exports fntstr2U.def
                (the MMP's `MACRO KMaxGlyphCacheMemory=32768` is kept)

Output: `genuine/build/FNTSTR.DLL` (252 exports, 176 PE2 import slots from
euser/efsrv/gdi/fbscli/bitgdi/estor -- estor x9, bound from `estor3.def`).
This replaces the link-only fntstore stub that
genuine/fbs/imports/fntstore_stub.cpp and genuine/gdi/imports/
fntstore_stub.cpp currently compile INTO their images; wiring FNTSTR.DLL in
as an external provider for FBSERV/GDI (drop the stub, add an `fntstore`
provider block) belongs to the fbs/gdi owners.

## Limitations

* ESTOR is now a genuine external provider: the substitute `s32*.h` headers and
  `estor_stub.cpp` are retired; the genuine store `INC/` headers are casefolded
  into `inc/` by `build_include_tree`, and 9 stream/store symbols bind ESTOR.DLL
  ordinals from `eabi/estor3.def`.  .gdr font file loading
  (CFontStoreFile::ConstructL, src/FNTBODY.CPP:67) now uses genuine store code.
  Remaining ESTOR gaps: 59 of its 771 export slots are traps (39 non-ABSENT
  `_ZTI` typeinfo objects under `-fno-rtti`, 20 `ABSENT` def entries), and the
  weakcrypto headers (`pbe.h`, `pbedata.h`, `pbencryptor.h`) are absent from
  the workspace, so pbe.dll-only virtuals leave `KErrNotSupported` and
  password-based encryption is unavailable (see `genuine/estor/README.md`).
  Everything else -- CFontStore::NewL / GetNearestFont* / InstallRasterizerL,
  CBitmapFont metrics/Rasterize, COpenFont session caches, ShaperCache,
  linked-typeface specs -- is genuine code.
* ECOM is stubbed the same way (no registry, no server): with no ECOM, no
  rasterizer/shaper plug-ins can be instantiated.  FBSERV installs
  rasterizers directly through CFontStore::InstallRasterizerL.
* 49 of the 252 export slots are trap stubs (`push <ord>; jmp
  E32MissingExportTrap`): the .def's typeinfo/vtable objects (built with
  -fno-rtti, as in every genuine image here) and a block of stale
  linked-typeface API (CLinkedTypefaceElement/TLinkedTypefaceSpecArgs and
  friends, including a literal `_ZNPlaceholderAbsent`) that the current
  sources no longer define.  Trapping preserves every later ordinal;
  calling one panics with its .def ordinal.
* `obj/fntstr_traps.json` records exactly which slots are trapped; the test
  verifies each trap pushes its own ordinal.
