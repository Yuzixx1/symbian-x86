# genuine/appfw -- genuine APPARC.DLL, APFILE.DLL, APGRFX.DLL

Built from the read-only upstream sources named by the real MMPs in
`upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture`:

| image       | MMP              | UID3        | exports | genuine | trapped | import providers |
|-------------|------------------|-------------|---------|---------|---------|------------------|
| APPARC.DLL  | group/APPARC.MMP | 0x10003A3D  | 346     | 250     | 96      | euser, efsrv, gdi, bafl |
| APFILE.DLL  | group/APFILE.MMP | 0x10003A3B  | 113     | 36      | 77      | euser, efsrv, bafl, apgrfx, apserv |
| APGRFX.DLL  | group/APGRFX.MMP | 0x10003A3C  | 443     | 259     | 184     | euser, efsrv, gdi, bitgdi, fbscli, ws32, bafl, apparc |

All three are the non-UIF (`!SYMBIAN_UNIVERSAL_INSTALL_FRAMEWORK`) branch with
the legacy eabi .def export orders, so they match the ordinals the
genuine APLIST/APSERV images (../aplist) already bind their import blocks
against.  APGRFX sits at exactly 8/8 provider blocks, the loader cap
(variant/qemu_variant.h KE32MaxImportDlls).

Compiled into every image: the four APMIME translation units (no resident
APMIME.DLL exists to import from).

Absent-component substitutions, in imports/ only (all fail honestly instead of
inventing behaviour):

- ESTOR (s32*.h/estor.h): no stream store; every transfer leaves
  KErrNotSupported.  Extended for appfw with CStreamDictionary, KNullStreamId,
  CEmbeddedStore, HBufBuf hosting, `RBufWriteStream::Truncate`,
  `RDesReadStream::Open`, `RBufReadStream::Open`, `MStreamBuf::SeekL/Release`
  and `CStreamStore::Position`.
- ECOM: no registered plug-ins; CreateImplementationL leaves KErrNotFound,
  ListImplementationsL returns an empty list, FinalClose/Destroyed are no-ops.
- CENREP: every access reports KErrNotFound ("no overrides configured").
- CAF (caf/content.h substitute): content objects cannot be created
  (KErrNotFound), attributes report KErrNotSupported; the closed-content /
  DRM-envelope checks therefore never fire.

RTTI/vtable exports and the legacy defs' ABSENT slots point at a
`E32MissingExportTrap` panic stub carrying the ordinal asked for.

Validate with `python3 tools/r1_genuine_appfw_test.py` (builds, then checks
frame, positional exports, traps, import blocks, identity literals and
read-only provenance of the source trees).
