// Port startup glue for the genuine EWSRV E32.  app_main() is called by the
// port's user/start.S after the loader has bound all EUSER PE2 imports.
#include <e32std.h>
#include <e32debug.h>

extern "C" int app_main(void);
extern "C" void process_exit(int) __attribute__((noreturn));

GLREF_C TInt E32Main();   // genuine ws_main.cpp entry point
// Genuine static constructors (CEvent) are folded into .data by link_ewsrv.ld
// and run by user/start.S's _start (weak __init_array_start/__init_array_end
// walk) before app_main -- the port-wide app-entry mechanism.  Do NOT walk
// them here as well: that would run every initialiser twice.

extern "C" int app_main(void)
    {
    RDebug::Printf("EWSRV: genuine window server starting\r\n");
    TInt r = E32Main();
    RDebug::Printf("EWSRV: E32Main returned %d\r\n", (int)r);
    process_exit(r);
    return (int)r;
    }
