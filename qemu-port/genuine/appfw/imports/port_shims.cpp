// port_shims.cpp -- x86/PC port glue for the genuine APLIST/APSERV build.
// PORT GLUE, not Symbian source.
//
// Two things live here, both because this port's EUSER is narrower than the
// reference SDK's:
//
//  1. operator new/delete over a static arena.  The port kernel installs no
//     RAllocator on user threads and EUSER.DLL exports no operator new/delete,
//     so the genuine sources' `new(ELeave)` needs a port arena.  Same shape as
//     genuine/gdi/imports/port_shims.cpp and genuine/ewsrv/ewsrv_shims.cpp.
//
//  2. Dll::Tls/SetTls/FreeTls.  The staged EUSER.DLL this port ships was built
//     without the thread-local-storage exports (same gap the graphics chunk
//     documents), and CApaAppList uses them for its per-thread app-list pointer
//     (CApaAppList::Self), so one static slot per image stands in.
//
// E32MissingExportTrap is the target of the generated trap stubs for genuine
// export slots this tree cannot implement; it panics with the ordinal asked for.
#include <e32std.h>
#include <e32base.h>

// -- 1. heap -----------------------------------------------------------------
static char   sArena[256 * 1024];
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

// -- 2. missing-export trap --------------------------------------------------
_LIT(KE32MissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KE32MissingExportCategory,aOrdinal);
	}

// -- 3. DLL thread-local storage --------------------------------------------
static void* sTlsSlot = 0;
TAny* Dll::Tls() { return sTlsSlot; }
TInt Dll::SetTls(TAny* aPtr)
	{
	sTlsSlot = aPtr;
	return KErrNone;
	}
void Dll::FreeTls() { sTlsSlot = 0; }

// -- 4. image file name -------------------------------------------------------
// apapp... apaapp.cpp's TApaApplicationFactory::FullAppFileNameL uses the
// image's own path as the TParse base for an application name.  The loader
// does not yet hand images their own path, so the name is empty and the parse
// resolves the app name against KApplicationLocation alone.
void Dll::FileName(TFileName& aFileName)
	{
	aFileName.Zero();
	}
