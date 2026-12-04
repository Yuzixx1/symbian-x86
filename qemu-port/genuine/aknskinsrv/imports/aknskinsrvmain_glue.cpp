// aknskinsrvmain_glue.cpp -- EXE port glue for the genuine AknSkinSrv build.
// PORT GLUE, not Symbian source.
//
// Same shape as genuine/apsexe/imports/port_shims.cpp: user/start.S calls
// app_main(), which here calls the genuine E32Main (AknsSrvMain.cpp:
// `return CAknsSrv::ThreadStart();`) and returns its code to start.S's
// process_exit.  CAknsSrv::ThreadStart is a genuine AKNSKINSRV.DLL export
// (EABI/AKNSKINSRVU.DEF ordinal 110), bound as this image's one PE2 import.
#include <e32std.h>

// The genuine TU (AknsSrvMain.cpp) defines E32Main; the genuine e32 headers
// declare it, so this declaration matches whichever linkage that TU used.
TInt E32Main();

extern "C" int app_main(void)
    {
    return E32Main();
    }
