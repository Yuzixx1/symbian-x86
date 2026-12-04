// port_shims.cpp -- x86/PC port glue for the genuine APSTART build.
// PORT GLUE, not Symbian source.
//
// Same shape as genuine/aplist/imports/port_shims.cpp: the port kernel installs
// no RAllocator on user threads and EUSER.DLL exports no operator new/delete,
// so the genuine source's `delete` (reached through CApaAppStart's deleting
// destructor) needs a port arena.  CApaAppStart itself is constructed through
// the inlined `new(ELeave)` -> User::AllocZL path, which comes from EUSER as a
// genuine import.
//
// E32MissingExportTrap is the target of the generated trap stubs for genuine
// export slots this tree cannot implement; it panics with the ordinal asked
// for.  APSTART's genuine def (eabi/apstartu.def) has one fully implemented
// export, so no trap slot is expected in this image.
#include <e32std.h>
#include <e32base.h>

// -- heap ---------------------------------------------------------------------
static char   sArena[64 * 1024];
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

// -- missing-export trap --------------------------------------------------------
_LIT(KE32MissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KE32MissingExportCategory,aOrdinal);
	}
