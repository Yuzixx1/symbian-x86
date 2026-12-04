// camenuserver_glue.cpp -- EXE entry bridge for the genuine camenuserver.
//
// The port's start.S calls app_main() after the freestanding runtime init;
// the genuine E32Main lives in srvsrc/menusrvmain.cpp (RunCaServer).
extern TInt E32Main();

extern "C" int app_main(void)
    {
    return E32Main();
    }
