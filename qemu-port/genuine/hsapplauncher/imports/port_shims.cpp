// port_shims.cpp -- x86/PC port glue for the genuine hsapplicationlauncher
// build.  Same shape as genuine/homescreen/imports/port_shims.cpp:
//
//  1. operator new/delete over a static arena: the port kernel installs no
//     RAllocator on user threads and the staged genuine EUSER.DLL exports no
//     operator new/delete, so the genuine sources' new(ELeave) needs one.
//  2. E32MissingExportTrap: the launcher image is an EXE with no exports;
//     this trap exists only for symmetry with the other genuine chunks.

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
void operator delete(void* aPtr) noexcept { (void)aPtr; }
void operator delete[](void* aPtr) noexcept { (void)aPtr; }
void operator delete(void* aPtr, unsigned int) noexcept { (void)aPtr; }
void operator delete[](void* aPtr, unsigned int) noexcept { (void)aPtr; }

extern "C" void E32MissingExportTrap(TInt aOrdinal)
    {
    _LIT(KE32MissingExportCategory, "E32MissingExport");
    User::Panic(KE32MissingExportCategory, aOrdinal);
    }
