# genuine/apsexe -- the GENUINE APSEXE.EXE launcher

`APSEXE.EXE` is the process launcher for the AppArc server: its whole
upstream body (appfw/apparchitecture/apsexe/APSMAIN.CPP) is

    TInt E32Main()
        {
        return ApaServThreadStart();
        }

`ApaServThreadStart` (apserv_legacyu.def ordinal 34, `APSERV.DLL`) creates the
`!AppListServer` server thread.  APSTART.DLL is only the starter library --
its `CApaAppStart` is driven by SYSAGT/SysStart; the launcher that brings the
server up is this EXE (APSEXE.MMP, TARGETTYPE EXE, UID3 0x10003A3F,
LIBRARY euser.lib apserv.lib, epocstacksize 0x3000, no deffile).

Build: `python3 genuine/apsexe/build_apsexe.py` from qemu-port/ (or
`tools/r1_genuine_apsexe_test.py`, which builds then verifies).  Output:
`genuine/build/APSEXE.EXE`, validated by `tools/e32read.py`.

Layout:

- `build_apsexe.py` -- builder: unmodified `APSMAIN.CPP` compiled with the
  `tools/genuine_build.py` convention set, PE2-packed by `genuine/pack_multi.py`
  with one import block per MMP LIBRARY provider (euser, apserv), two-pass
  link so the IAT follows `.text`.
- `imports/port_shims.cpp` -- the only port glue: `app_main()` calling the
  genuine `E32Main` (the port loader enters via `user/start.S`; same shape as
  `ecom/port_entry.cpp`).  No substitute headers were needed:
  `inc/APASVST.H` is upstream.
- `link_exe_apsexe.ld` -- EXE layout (code 0x400000, data 0x500000), no
  export pad: an EXE has no export directory.
- `inc/`, `obj/` -- generated casefold include tree and scratch (git-ignored).
