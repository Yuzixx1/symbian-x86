// Port startup glue for the genuine WSERV.E32 (classic/non-NGA window server).
//
// app_main() is called by the port's user/start.S once the loader has bound
// every PE2 import; the genuine server entry point is E32Main() in
// nonnga/SERVER/WSTOP.CPP (no other file in the tree defines it for this
// build).  This is the same shape as genuine/ewsrv/ewsrv_glue.cpp: run the C++
// static constructors that link_wserv.ld folded into .data, then hand control
// to the genuine server loop.
#include <e32std.h>
#include <e32debug.h>

extern "C" int app_main(void);
extern "C" void process_exit(int) __attribute__((noreturn));

GLREF_C TInt E32Main();   // genuine nonnga/SERVER/WSTOP.CPP entry point

extern "C" int app_main(void)
	{
	// The C++ static constructors that link_wserv.ld folds into .data are
	// run by user/start.S's _start (weak __init_array_start/__init_array_end
	// walk) before app_main is called -- the port-wide app-entry mechanism
	// every image built this way shares.  Do NOT walk them here as well:
	// that would run every initialiser twice.
	// The allocator the genuine server sees: WSERV's first allocating
	// statement is `iServer=CWindowServer::NewL()` (WSTOP.CPP:401) ->
	// `new(ELeave) CWindowServer` (SERVER.CPP:633, User::AllocZL(0xbc)), and
	// User::Alloc*/Free in EUSER all resolve to
	// `RAllocator::...(Exec::Heap(), n)`.  Exec::Heap() is fast exec 1 =
	// TheCurrentThread->iAllocator, which this port never creates itself: the
	// loader's ring-3 entry veneer runs the genuine UserHeap::SetupThreadHeap
	// (euseru.def:1360) first, building the RHeap from the image header's
	// iHeapSizeMin/iHeapSizeMax (4096/1048576).  A 4 KiB initial heap is ample
	// for a 188-byte cell, and the RHeap grows its chunk up to iHeapMaxSize, so
	// no port-side heap is installed here.  This line is the serial proof that
	// the veneer heap exists and satisfies that first cell before any genuine
	// code runs.
	{
	RAllocator& heap = User::Allocator();
	TAny* cell = User::Alloc(188);   // sizeof(CWindowServer), SERVER.CPP:633
	TInt biggest = 0;
	const TInt avail = heap.Available(biggest);   // virtual, no EUSER import
	RDebug::Printf("WSERV: thread heap %08x first-cell(188) %08x avail %d "
				   "biggest %d\r\n", (unsigned)(TLinAddr)&heap,
				   (unsigned)(TLinAddr)cell, (int)avail, (int)biggest);
	User::Free(cell);
	}
	RDebug::Printf("WSERV: genuine window server starting\r\n");
	TInt r = E32Main();
	RDebug::Printf("WSERV: E32Main returned %d\r\n", (int)r);
	// [WSGLUE] A genuine server thread never returns from E32Main: it enters
	// CWsTop::RunServerL's scheduler and only comes back on a real shutdown
	// (or a leave, which E32Main panics on).  KErrNone here therefore means
	// WSTOP.CPP's duplicate-instance path (StartL -> KErrAlreadyExists ->
	// "duplicate instance - clean exit"): this thread was re-entered through
	// start.S because the port cannot dispatch a genuine RThread::Create
	// function (SERVER.CPP:165's idle thread), and the real server is already
	// serving on the process's original thread, which holds the event hook.
	// Exiting the process for this return kills pid 19 (and with it that hook
	// owner: DThread::Exit -> K::EThrdEventHookDied, KERN 8).  Returning is
	// not enough either: user/start.S is `call app_main` followed by
	// `call process_exit(%eax)`, so a return still reaches exec 115 and kills
	// the whole process.  This branch must therefore never return -- block on a
	// request status that nothing will ever complete (EUSER's
	// User::WaitForRequest is already an import of this image; RSemaphore and
	// User::WaitForAnyRequest are not in the 575-slot import set), so start.S
	// never reaches process_exit.  Genuine shutdown keeps the old path.
	if (r == KErrNone)
		{
		RDebug::Printf("WSGLUE: duplicate instance r=%d - blocking forever, "
					   "never reaching process_exit\r\n", (int)r);
		TRequestStatus pending;   // KRequestPending, and no provider owns it
		for (;;)
			User::WaitForRequest(pending);
		}
	// [EXITDIAG] the only port-side exit of the server process: names this
	// call site and the returned reason so a WSERV death that never touched a
	// kernel kill path (E32Kill, exec 115/122/173) is still attributable.
	// Read-only: process_exit() is called with the same code as before.
	{
	RThread me;
	RProcess self;
	RDebug::Printf("EXITDIAG: site=wserv app_main pid=%u thr=%x type=%d "
				   "reason=%d cat=<WServ return> killer=%u/%x\r\n",
				   (unsigned)self.Id().Id(), (unsigned)me.Id().Id(),
				   2 /*EExitTerminate: a returned E32Main*/,
				   (int)r, (unsigned)self.Id().Id(), (unsigned)me.Id().Id());
	}
	process_exit(r);
	return (int)r;
	}
