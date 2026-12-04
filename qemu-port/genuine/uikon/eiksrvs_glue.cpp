// eiksrvs_glue.cpp -- EXE port glue for the genuine UIKON eiksrvs build.
// PORT GLUE, not Symbian source.
//
// Same shape as genuine/aknskinsrv/imports/aknskinsrvmain_glue.cpp:
// user/start.S calls app_main(), which here calls the genuine E32Main
// (EIKSRVS.CPP: RunServer() -- User::RenameThread(EIKAPPUI_SERVER_THREAD_NAME)
// then CEikServEnv + CEikServAppUiServer::NewL inside the OOM retry loop) and
// returns its code to start.S's process_exit.  Every body EIKSRVS.CPP calls
// is a genuine resident export (EUSER / EIKCORE / EIKSRV), bound as this
// image's PE2 imports.
#include <e32std.h>

// The genuine TU (EIKSRVS.CPP) defines E32Main; the genuine e32 headers
// declare it, so this declaration matches whichever linkage that TU used.
TInt E32Main();

extern "C" int app_main(void)
    {
    return E32Main();
    }
