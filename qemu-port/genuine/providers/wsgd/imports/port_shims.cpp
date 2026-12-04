// port_shims.cpp -- x86/PC port substitutes for WSGRAPHICDRAWER.DLL (wsgd provider).
// NOT Symbian source.
//
// This file belongs to qemu-port/genuine/providers/wsgd/ (the WSGRAPHICDRAWER.DLL
// provider chunk).  It is a deliberate, documented copy of the choices
// genuine/providers/imports/port_shims.cpp and genuine/hal/hal_glue.cpp made,
// kept local so this provider owns every substitute it links against.
//
//   User::Alloc / User::Free   The port kernel installs no RAllocator on user
//                              threads, so EUSER.DLL's User::Alloc dereferences
//                              a NULL thread allocator and faults.  A bump
//                              allocator over a static arena keeps the genuine
//                              CWsGraphicDrawer/CWsPlugin construction path
//                              (which allocates through User::Alloc) alive.
//
//   operator new/delete        EUSER.DLL exports no operator new/delete at all
//                              and the genuine drawer code writes C++ objects
//                              (new(ELeave) CPimpl, CWsGraphicMsgBufParser ...),
//                              so they route to the same arena.
//
//   E32MissingExportTrap       Target of the generated trap stubs for genuine
//                              export slots no source in this source drop
//                              implements (build_wsgd.py).  User::Panic is the
//                              genuine EUSER export, so a caller of such a slot
//                              panics with the ordinal it asked for instead of
//                              jumping into unrelated code.
#include <e32std.h>
#include <e32base.h>

/* -- heap ------------------------------------------------------------------ */
static char     sArena[96 * 1024];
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

TInt User::AllocSize(TInt& /*aTotalAllocSize*/)
	{
	return sizeof(sArena) - (TInt)sArenaUsed;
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
