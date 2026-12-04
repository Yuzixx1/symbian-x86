// port_shims.cpp -- x86/PC port glue for the genuine AKNICON/AKNSKINS build.
// PORT GLUE, not Symbian source.  Same shape as the aplist chunk's shims:
// the port EUSER installs no RAllocator on user threads and exports no
// operator new/delete, and the genuine sources' new(ELeave) needs an arena.
#include <e32std.h>
#include <e32base.h>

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

// E32MissingExportTrap is the target of the generated trap stubs for genuine
// export slots this tree cannot implement; it panics with the ordinal asked for.
_LIT(KE32MissingExportCategory,"E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
    {
    User::Panic(KE32MissingExportCategory,aOrdinal);
    }
