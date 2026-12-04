// Port startup glue for the GENUINE font & bitmap server (FBSERV.E32).
//
// FBSERV.MMP's real entry point is FBSMAIN.CPP's `GLDEF_C TInt E32Main()`, but
// an E32 EXE must enter through the port's user/start.S, which calls
// app_main() and then process_exit() (genuine/ewsrv/ewsrv_glue.cpp does the
// same for EWSRV).  This is that one-line bridge, plus nothing else: FBSERV has
// no .init_array (../build_fbs.py fails the build if one appears, because the
// port's loader runs no static initialisers), so no constructor loop is needed.
#include <e32std.h>
#include <e32debug.h>
#include <u32std.h>

extern "C" int app_main(void);
extern "C" void process_exit(int) __attribute__((noreturn));

GLREF_C TInt E32Main();          // genuine FBSMAIN.CPP entry point

/* Our E32Run calls Kern::ProcessCreate directly, which does not create the
 * user thread heap (genuine RProcess::Create does that via
 * UserHeap::SetupThreadHeap).  Without it Exec::Heap() is 0 and CTrapCleanup::New()
 * derefs NULL at FbsMain()+0x58.  Same genuine EUSER export the ESTART/ESHELL
 * glue uses (ord 1360 in euseru.def). */
extern "C" TInt euser_setup_thread_heap(TInt, SStdEpocThreadCreateInfo&)
    __asm__("_ZN8UserHeap15SetupThreadHeapEiR24SStdEpocThreadCreateInfo");

static void ensure_thread_heap()
    {
    static SStdEpocThreadCreateInfo info;   /* zero-initialised static */
    info.iAllocator = 0;
    info.iHeapInitialSize = 0x1000;
    info.iHeapMaxSize = 0x100000;
    TInt r = euser_setup_thread_heap(0, info);
    RDebug::Printf("FBSERV: thread heap via EUSER SetupThreadHeap r=%d", (int)r);
    }

/* The port's loader re-enters app_main() for a second thread of the same
 * process (the same re-entry EFILE and WSERV see).  Genuine E32Main must run
 * once: it constructs the server and creates the FbsSharedChunk, and a second
 * pass makes CheckFbsNotRunning() find that chunk and
 * Panic(EFbsPanicStartupFailed) with reason 5.  Re-entrant callers return
 * cleanly instead, exactly as efile_glue.cpp's app_main does. */
static volatile int sEntered = 0;

extern "C" int app_main(void)
    {
    if (__sync_lock_test_and_set(&sEntered, 1))
        {
        RDebug::Printf("[FBSDIAG] duplicate app_main - clean return");
        return 0;
        }
    ensure_thread_heap();
    TInt r = E32Main();
    process_exit(r);
    return (int)r;
    }
