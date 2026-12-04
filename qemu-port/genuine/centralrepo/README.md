# genuine/centralrepo -- the GENUINE Central Repository client + server

Builds the real Symbian Central Repository as PE2 E32 images:

    python3 genuine/centralrepo/build_centralrepo.py        # from qemu-port/
    python3 tools/r1_genuine_centralrepo_test.py            # end-to-end validation
    python3 tools/r1_genuine_centralrepo_test.py --no-build

Source (READ-ONLY): `upstream-symbian/oss.FCL.sf.os.persistentdata/
persistentstorage/centralrepository`, exactly the files the real MMPs name:

  cenrepcli.mmp  target centralrepository.dll, UID 0x1000008D/0x101FBC70,
                 2 sources (centralrepository.cpp clirep.cpp),
                 exports eabi/CENTRALREPOSITORYU.DEF (86 entries, positional)
  cenrepsrv.mmp  target centralrepositorysrv.exe, UID 0/0x10202BE9,
                 13 cenrepsrv sources + 5 common/src sources (datatype,
                 inifile, cregen, heaprepos, panic), EPOCFIXEDPROCESS,
                 EPOCHEAPSIZE 0x1000 0x200000

Output: `genuine/build/CENTRALREPOSITORY.DLL` -- 86 exports (49 implemented,
37 trapped), 44 PE2 imports from euser; and
`genuine/build/CENTRALREPOSITORYSRV.E32` -- 263 PE2 imports from
euser/efsrv/estor, no exports.  Rebuilds are byte-identical.

This replaces the centralrepository substitute stub compiled INTO
genuine/bafl/imports (centralrepository_stub.cpp); wiring CENTRALREPOSITORY.DLL
in as an external provider for BAFL (drop the stub, add a
`centralrepository` provider block) belongs to that owner -- nothing outside
genuine/centralrepo/ and tools/r1_genuine_centralrepo_test.py is touched.

## Why the export ordinals matter

App frameworks and system settings bind CRepository **by ordinal**
(`centralrepository.lib` in client MMPs).  `eabi/CENTRALREPOSITORYU.def` is
that ordinal list and `tools/r1_genuine_centralrepo_test.py` verifies it
positionally: slot *n-1* of the export directory must hold the address of the
symbol def line *n* names.  37 slots are trap stubs (`push <ord>; jmp
E32MissingExportTrap`): 34 typeinfo/vtable objects (built with -fno-rtti, as
in every genuine image here) and the 3 remaining ABSENT-marked .def entries
the genuine build itself does not emit (CRepository::CreateSemaphore,
TransactionState, SetGetParameters).  Trapping preserves every later ordinal;
calling one panics with its .def ordinal.  `obj/centralrepository_traps.json`
records exactly which slots are trapped; the test verifies each trap pushes
its own ordinal.

## What is genuine, what is port glue

Compiled genuine and unmodified: every MMP-listed source, the `<centralrepository.h>`
public header, and the shared common/src parsers the server MMP compiles
(inifile, datatype, cregen, heaprepos, panic).

The client DLL links ONLY euser (as cenrepcli.mmp does): it is 100% genuine
source plus the standard port shims every image here carries
(`imports/port_shims.cpp`: operator new/delete over a static arena,
Dll::Tls/SetTls/FreeTls, E32MissingExportTrap -- same shape as
genuine/bafl/imports/port_shims.cpp).

`imports/` supplies what the tree genuinely lacks, link glue only:

* **stub libraries** (declaration-only usage, returning KErrNotSupported /
  KErrNotFound; `stub_libs.cpp`): CCommandLineArguments (main.cpp's argv
  parse -- Count() returns 1), BaflUtils::GetSystemDrive (fixed EDriveC),
  CActiveBackupClient (the Secure Backup Server does not exist here, so
  backup/restore client registration leaves KErrNotSupported) and
  BSUL::CIniFile16 (cache-policy ini parsing leaves KErrNotSupported so the
  built-in defaults apply).
* **charconv_stub.cpp**: a genuine UTF-8 encoder for the one
  CnvUtfConverter::ConvertFromUnicodeToUtf8 call inifile.cpp makes; not the
  full charconv library.
* **port_entry.cpp**: the one-line app_main -> E32Main trampoline the server
  EXE shares with genuine/ecom's port_entry.cpp.
* **headers**: none substituted -- <bacline.h>, <bautils.h>, <bsul/bsul.h>,
  <connect/abclient.h>, <utf.h>, <sacls.h> all resolve to the genuine
  upstream headers through the casefold include tree.

Providers are real PE2 import blocks with genuine .def ordinal order:
EUSER (bx86gcc/euseru.def), EFSRV (fileserver/eabi/efsrvu.def) and ESTOR
(store/eabi/estor3.def -- the genuine build/ESTOR.DLL that gives the server
real CDirectFileStore for its backup/restore streams).

## Build flags recorded for review

* `-fpermissive -std=gnu++14`: the genuine common/inc/datatype.h narrows
  {0xCCCCCC00} into a TInt32 aggregate and TServerSetting's operator==
  returns TInt -- both legal C++03/RVCT, both errors under C++20's stricter
  aggregate-narrowing and rewritten-candidate rules.  The F32 build manifest
  records -fpermissive for the same reason.
* `.init_array` discarded at link (link_exe_centralrepo.ld): the genuine
  sources emit static initialisers for namespace-scope objects; this port
  has no crt to run them, exactly as genuine/ecom/link_exe_ecom.ld handles
  its own server.
