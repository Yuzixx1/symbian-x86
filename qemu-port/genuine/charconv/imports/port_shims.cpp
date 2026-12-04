// port_shims.cpp -- the few E32 bodies CHARCONV.DLL needs that belong to the
// port rather than to any upstream component.
//
// PORT GLUE, not upstream source.  Same three items as
// genuine/etext/imports/port_shims.cpp and genuine/bafl/imports/port_shims.cpp:
//
// 1. operator new/delete over a static arena.  EUSER.DLL exports no
//    operator new/delete and the port installs no RAllocator on user
//    threads, so the image is linked freestanding.  The arena only backs
//    the C++ `new` uses inside the genuine sources.
// 2. E32MissingExportTrap(), the shared target for export slots that no
//    source in this tree implements (ABSENT spares in charcou.def) -- the
//    trap panics with the .def ordinal.
// 3. Dll::Tls/SetTls/FreeTls over one static slot: the staged EUSER.DLL does
//    not export them.  CHARCONV keeps its converter in per-image TLS
//    (TTlsData, charconv_tls.h), so one static slot per image is the right
//    granularity.
#include <e32std.h>
#include <e32base.h>
#include <e32svr.h>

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
static void* sTlsSlot = 0;
TAny* Dll::Tls() { return sTlsSlot; }
TInt Dll::SetTls(TAny* aPtr)
	{
	sTlsSlot = aPtr;
	return KErrNone;
	}
void Dll::FreeTls() { sTlsSlot = 0; }
