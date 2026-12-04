// port_shims.cpp -- x86/PC port glue for the genuine casoftwareregistry
// build.  Same shape as the hsmenuservice/hsapplication/hsdomainmodel port
// shims:
//  1. operator new/delete over a static arena: the port kernel installs no
//     RAllocator on user threads and the staged genuine EUSER.DLL exports no
//     operator new/delete, so the genuine sources' new expressions need one.
//  2. E32MissingExportTrap: fail-closed panic naming the ordinal asked for;
//     genuine def export slots with no implementing body point here.

static char   sArena[256 * 1024];
static unsigned sArenaUsed = 0;

void* operator new(unsigned int aSize)
    {
    unsigned n = (aSize + 7u) & ~7u;
    if (!n || sArenaUsed + n > sizeof(sArena))
        return 0;
    void* p = &sArena[sArenaUsed];
    sArenaUsed += n;
    return p;
    }

void* operator new[](unsigned int aSize) { return operator new(aSize); }
void operator delete(void* aPtr) { (void)aPtr; }
void operator delete[](void* aPtr) { (void)aPtr; }
void operator delete(void* aPtr, unsigned int) { (void)aPtr; }
void operator delete[](void* aPtr, unsigned int) { (void)aPtr; }

extern "C" void E32MissingExportTrap(TInt aOrdinal)
    {
    _LIT(KE32MissingExportCategory, "E32MissingExport");
    User::Panic(KE32MissingExportCategory, aOrdinal);
    }

// freestanding abort(): a fatal user panic is the fail-closed behaviour.
extern "C" void abort(void)
    {
    _LIT(KAbortCategory, "casoftwareregistry");
    User::Panic(KAbortCategory, 1);
    }
