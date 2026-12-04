// port_shims.cpp -- x86/PC port glue for the genuine AKNSKINSRV build.
// PORT GLUE, not Symbian source.  Same shape as the aplist/akngraphics
// chunks' shims: the port EUSER installs no RAllocator on user threads and
// exports no operator new/delete, so the genuine skin server's new/delete
// needs an arena.  Sized larger than akngraphics' 256 KiB because the server
// holds skin descriptor buffers and the wallpaper cache simultaneously.
#include <e32std.h>
#include <e32base.h>

// 512 KiB minimum: upstream AknSkins' chunk maintainer sizes its shared
// chunk at 160 KiB initial / 384 KiB max (AknsSrvChunkMaintainer.cpp:51-52),
// so anything less could fail a chunk-create for the wallpaper cache.
static char   sArena[512 * 1024];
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

// E32MissingExportTrap is the target of the generated trap stubs for genuine
// export slots this tree cannot implement; it panics with the ordinal asked
// for.
_LIT(KE32MissingExportCategory, "E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KE32MissingExportCategory, aOrdinal);
	}
