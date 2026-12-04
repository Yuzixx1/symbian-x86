#!/usr/bin/env python3
"""build_eiksrvs.py -- build the GENUINE EIKAPPUI server EXE (EIKSRVS.EXE)
from the UNMODIFIED upstream sources named by the real MMP:

  upstream-symbian/oss.FCL.sf.mw.classicui/commonuisupport/uikon/
      group/EIKSRVS.MMP (TARGET eiksrvs.exe, TARGETTYPE exe,
      UID 0x1000008D 0x10003A4A, epocstacksize 0x5000)
      -> ../srvsrc/EIKSRVS.CPP (E32Main -> RunServer: rename to
         EIKAPPUI_SERVER_THREAD_NAME, CEikServEnv +
         CEikServAppUiServer::NewL in the genuine OOM retry loop,
         Rendezvous, ExecuteD; publishes !EikAppUiServer)

This is a narrow driver over the proven pipeline in build_uikon.py: the
eiksrvs module description, compile flags/defines, casefold include tree,
provider .def resolution and the EXE link+pack recipe (port startup
user/start.S + user/runtime.c, glue eiksrvs_glue.cpp calling the genuine
E32Main, uid1 KExecutableImageUidValue, MMP stack/heap stamped, PE2 import
blocks bound by variant/e32load.cpp) are all imported from there, exactly
as the sibling DLL builds (eiksrv/eiksrvc) use them.  Upstream and
kernelhwsrv are compiled FROM, never written.

Output: qemu-port/genuine/build/EIKSRVS.EXE
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent          # qemu-port/genuine/uikon
sys.path.insert(0, str(HERE))

import build_uikon as bu                        # noqa: E402  (proven pipeline)


def main():
    bu.build_include_tree()
    bu.OBJ.mkdir(parents=True, exist_ok=True)
    bu.OUT.mkdir(parents=True, exist_ok=True)

    name = "eiksrvs"
    mod = bu.MODULES[name]
    out = bu.build_module(name, mod, bu.euser_ordinals())
    if out is None:
        raise SystemExit(f"[{name}] compile-only mode produced no image")

    r = bu.run(sys.executable, bu.TOOLS / "e32read.py", out, "--quiet")
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit(f"[{name}] e32read rejected {out}")
    print(f"[{name}] e32read: OK")
    print(f"OK {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
