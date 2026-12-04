/* port_shims.cpp -- x86/PC port substitutes for the three genuine provider
 * DLLs (HAL.DLL, SG.DLL, WSGRAPHICDRAWER.DLL).  NOT Symbian source.
 *
 * Everything here exists because this port's EUSER.DLL runs without the
 * kernel services a real Symbian process has.  Each substitute is chosen so
 * that the genuine code path above it still runs:
 *
 *   User::Alloc / User::Free   The port kernel installs no RAllocator on user
 *                              threads, so EUSER.DLL's User::Alloc dereferences
 *                              a NULL thread allocator and faults.  A bump
 *                              allocator over a static arena keeps the genuine
 *                              HAL::GetAll() (hal_main.cpp:105) path alive.
 *                              Same choice genuine/hal/hal_glue.cpp and
 *                              genuine/gdi/imports/port_shims.cpp made.
 *
 *   operator new/delete        EUSER.DLL exports no operator new/delete at
 *                              all, and the genuine window-server /
 *                              graphics-resource code writes C++ objects, so
 *                              they are routed to the same arena.
 *
 *   E32MissingExportTrap       Target of the generated trap stubs for genuine
 *                              export slots that no source in this source drop
 *                              implements (build_providers.py).  User::Panic is
 *                              the genuine EUSER export, so a caller of such a
 *                              slot panics with the ordinal it asked for
 *                              instead of jumping into unrelated code.
 */
#include <e32std.h>
#include <e32base.h>

/* -- heap ------------------------------------------------------------------ */
static char   sArena[192 * 1024];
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

TAny* User::Alloc(TInt aSize)
	{
	if (aSize <= 0)
		return 0;
	return ArenaAlloc((unsigned)aSize);
	}

TInt User::AllocSize(TAny* aPtr)
	{
	(void)aPtr;
	return 0;                       /* unknown chunk size: callers only use
	                                   this to Free, which is a no-op here */
	}

void User::Free(TAny* /*aPtr*/)
	{
	}

void* operator new(unsigned int aSize)              { return ArenaAlloc(aSize); }
void* operator new[](unsigned int aSize)            { return ArenaAlloc(aSize); }
void operator delete(void*)                         { }
void operator delete(void*, unsigned int)           { }
void operator delete[](void*)                       { }
void operator delete[](void*, unsigned int)         { }

/* -- trap for unimplemented genuine export slots --------------------------- */
_LIT(KE32MissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KE32MissingExportCategory,aOrdinal);
	}
