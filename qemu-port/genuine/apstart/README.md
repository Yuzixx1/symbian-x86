# genuine/apstart -- the GENUINE APSTART image

Builds `genuine/build/APSTART.DLL` from the unmodified upstream sources named
by the real MMP `upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture/apstart/`:

    apstart.mmp   TARGET apstart.dll   TARGETTYPE dll
                  UID 0x1000008D 0x200086A0
                  SOURCE apstart.cpp apststd.cpp
                  LIBRARY euser.lib apparc.lib apgrfx.lib
    eabi/apstartu.def   one NONAME export, ordinal 1: _ZN12CApaAppStart4NewLEv

APSTART is the CApaAppStart starter (the CApaStarter derivee SysAgt/SysStart
use): it opens an RApaLsSession to the `!AppListServer` server, waits for the
app list's initial population (10 s timeout, KErrTimedOut), and starts
applications through RApaLsSession::StartApp with a rendezvous status.

Two things the naming in older ROM listings gets wrong, settled by the MMP:

* The genuine image is a **DLL**, not an EXE.  The export directory is what
  binds apstart.lib ordinal 1 against.
* The EXE that **launches** the !AppListServer process is `apsexe.exe`
  (`group/APSEXE.MMP`, `apsexe/APSMAIN.CPP`: `E32Main() { return
  ApaServThreadStart(); }`, LIBRARY euser apserv, UID3 0x10003A3F).  That is a
  different component; this chunk does not build it.

## Layout

    build_apstart.py          build (single module, one MMP)
    link_dll_apstart.ld       same layout as the other genuine DLL chunks
    imports/inc/apastarter.h  substitute header: the SDK-era CApaStarter base
                              header is not in the upstream tree; declares the
                              base exactly as apstart.h overrides it
    imports/port_shims.cpp    arena operator new/delete (the port's EUSER
                              exports none) + E32MissingExportTrap
    inc/, obj/                generated (casefold include tree, objects)

Conventions come from `tools/genuine_build.py`; PE2 packing from
`genuine/pack_multi.py`; the two-pass link from `genuine/aplist/build_aplist.py`.
Providers follow the MMP's LIBRARY line: EUSER (20 slots), APPARC
(CApaCommandLine, 4), APGRFX (RApaLsSession, 6) -- 30 imports, 3/9 blocks.

## Build and verify

    python3 genuine/apstart/build_apstart.py         # from qemu-port/
    python3 tools/r1_genuine_apstart_test.py         # build + verify, no QEMU

The test checks e32read validity, the header CRC, the UID frame (0x10000079 /
0x1000008D / 0x200086A0, KImageDll, V-format, PE2), the export directory
positionally against eabi/apstartu.def (NewL implemented at ordinal 1, no
traps), the import blocks against the genuine provider defs, the MMP shape,
and that the read-only source trees stayed clean.
