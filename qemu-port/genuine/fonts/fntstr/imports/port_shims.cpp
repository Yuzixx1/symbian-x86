// port_shims.cpp -- the few E32 bodies FNTSTR.DLL needs that belong to the
// port rather than to any upstream component.
//
// PORT GLUE, not upstream source.  Three things, all following
// genuine/fbs/imports/port_shims.cpp:
//
// 1. operator new/delete over a static arena.  EUSER.DLL exports no
//    operator new/delete and the port installs no RAllocator on user
//    threads, so the image is linked freestanding.  Font-store objects the
//    caller passes an RHeap* for are allocated through that heap (genuine
//    behaviour); the arena only backs the C++ `new` uses inside the
//    genuine sources.
// 2. E32MissingExportTrap(), the shared target for export slots that no
//    source in this tree implements (see ../build_fntstr.py
//    NO_SOURCE_TRAP_PREFIXES) -- the trap panics with the .def ordinal.
// 3. Dll::Tls/SetTls/FreeTls over one static slot: the staged EUSER.DLL does
//    not export them.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>

// -- 1. heap -----------------------------------------------------------------
// Port-only arena: 64 KiB is plenty because every sizeable allocation in
// FNTSTR.DLL (font stores, file buffers) goes through RHeap; the arena only
// backs the small fixed plain-new objects in the genuine sources.
static char   sArena[65536];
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
static void* sTlsSlot = 0;
TAny* Dll::Tls() { return sTlsSlot; }
TInt Dll::SetTls(TAny* aPtr)
	{
	sTlsSlot = aPtr;
	return KErrNone;
	}
void Dll::FreeTls() { sTlsSlot = 0; }
