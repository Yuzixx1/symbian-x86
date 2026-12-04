// port_shims.cpp -- the few E32 bodies CENTRALREPOSITORY.DLL and
// CENTRALREPOSITORYSRV.E32 need that belong to the port rather than to any
// upstream component.
//
// PORT GLUE, not upstream source, following
// genuine/bafl/imports/port_shims.cpp:
//
// 1. operator new/delete over a static arena.  EUSER.DLL exports no
//    operator new/delete and the port installs no RAllocator on user
//    threads, so the image is linked freestanding.
// 2. E32MissingExportTrap(), the shared target for export slots that no
//    source in this tree implements -- the trap panics with the .def
//    ordinal.
// 3. Dll::Tls/SetTls/FreeTls over one static slot: the staged EUSER.DLL
//    does not export them (the client's clirep.cpp uses Dll::Tls to carry
//    its per-thread repository list).
#include <e32std.h>
#include <e32base.h>
#include <exec_enum.h>        // EExecThreadId (build/export/exec_enum.h)

// -- 1. heap -----------------------------------------------------------------
static char   sArena[1024 * 1024];
static unsigned sArenaUsed = 0;

static void* ArenaAlloc(unsigned aSize)
	{
	unsigned n = (aSize + 7u) & ~7u;
	if (!n || sArenaUsed + n > sizeof(sArena))
		return 0;
	void* p = &sArena[sArenaUsed];
	sArenaUsed += n;
	return p;
	}

void* operator new(unsigned int aSize)              { return ArenaAlloc(aSize); }
void* operator new[](unsigned int aSize)            { return ArenaAlloc(aSize); }
void operator delete(void*)                         { }
void operator delete(void*, unsigned int)           { }
void operator delete[](void*)                       { }
void operator delete[](void*, unsigned int)         { }

// -- 2. trapped genuine export slots ----------------------------------------
_LIT(KMissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KMissingExportCategory,aOrdinal);
	}

// -- 3. thread-local storage -------------------------------------------------
// Genuine Dll::Tls is per-thread TLS owned by EUSER; the staged EUSER.DLL
// exports no such slot, so this shim owns the value.  A single static slot is
// wrong in this port: the DLL image's data is shared by every process mapped
// onto it, so a session handle cached by one process (EIKSRVS) leaked into
// every other (BCTESTPANE then sent EInitialise on a handle outside its own
// handle table -> KERN-EXEC 0).  Key a small static table by the calling
// thread's id instead: the table is shared like any image datum, but the
// key restores the genuine per-thread isolation.
static const TInt KPortTlsSlots = 64;
static struct
	{
	TInt  iUsed;      // 0 = free slot
	TInt  iThreadId;
	TAny* iValue;
	} sTls[KPortTlsSlots];

// Exec::ThreadId is slow exec 38 over the current-thread pseudo-handle
// (exec_user.h:576, SLOW_EXEC1(EExecThreadId)); the generated body is
// MSVC-dialect asm GNU as cannot assemble, so this is the port's AT&T
// transliteration -- the precedent of hal_glue.cpp's Exec::HalFunction
// (same "i" immediate into EAX, arg in ECX, int $0x21).
static TInt PortCurrentThreadId()
	{
	TInt r;
	__asm__ volatile(
		"mov %1, %%eax\n\t"
		"int $0x21\n\t"
		: "=a"(r)
		: "i"(EExecThreadId), "c"(KCurrentThreadHandle)
		: "memory");
	return r;
	}

// The current thread's value slot, claiming an empty one when aCreate.
static TAny** PortTlsSlot(TBool aCreate)
	{
	TInt id = PortCurrentThreadId();
	TInt free = -1;
	for (TInt i = 0; i < KPortTlsSlots; ++i)
		{
		if (sTls[i].iUsed)
			{
			if (sTls[i].iThreadId == id)
				return &sTls[i].iValue;
			}
		else if (free < 0)
			free = i;
		}
	if (!aCreate || free < 0)
		return 0;
	sTls[free].iUsed = 1;
	sTls[free].iThreadId = id;
	sTls[free].iValue = 0;
	return &sTls[free].iValue;
	}

TAny* Dll::Tls()
	{
	TAny** slot = PortTlsSlot(EFalse);
	return slot ? *slot : 0;
	}

TInt Dll::SetTls(TAny* aPtr)
	{
	TAny** slot = PortTlsSlot(ETrue);
	if (!slot)
		return KErrNoMemory;    // table exhausted: genuine SetTls's only error
	*slot = aPtr;
	return KErrNone;
	}

void Dll::FreeTls()
	{
	TInt id = PortCurrentThreadId();
	for (TInt i = 0; i < KPortTlsSlots; ++i)
		if (sTls[i].iUsed && sTls[i].iThreadId == id)
			{
			sTls[i].iUsed = 0;
			sTls[i].iValue = 0;
			break;
			}
	}
