// Port glue for the LOCALFS.FSY image (genuine FAT32 file system as a PE2 DLL).
//
// The file system itself is unmodified kernelhwsrv/ source
// (userlibandfileserver/fileserver/sfat32/*, the efat32.mmp TARGET): its
// factory CreateFileSystem() is export ordinal 1 (sfat32/sl_main.cpp).  This
// file supplies only what a freestanding image needs and that EUSER.DLL does
// not export: the C++ allocation operators, the mem* helpers and a valid
// loader entry slot.
//
// The heap is a static bump allocator inside the image's own .bss.  Resident
// modules are never unloaded and the port file server is single-threaded, so a
// monotonic arena is the same arrangement the other port provider images use
// (genuine/efat32/dll_glue.cpp); it is sized for a FAT32 mount and its caches.

#include <stddef.h>

static const unsigned KHeapBytes = 1024 * 1024;   // 1 MiB: mount CBs + FAT cache
static char sHeap[KHeapBytes];
static unsigned sUsed = 0;

static void* qalloc(size_t n)
    {
    n = (n + 15u) & ~size_t(15u);
    if (!n || sUsed + n > KHeapBytes) return 0;
    void* p = &sHeap[sUsed];
    sUsed += (unsigned)n;
    return p;
    }

void* operator new(unsigned int n) { return qalloc(n); }
void* operator new[](unsigned int n) { return qalloc(n); }
void operator delete(void*) {}
void operator delete[](void*) {}
void operator delete(void*, unsigned int) {}
void operator delete[](void*, unsigned int) {}

extern "C" void* memcpy(void* d, const void* s, size_t n)
    {
    unsigned char* a = (unsigned char*)d;
    const unsigned char* b = (const unsigned char*)s;
    while (n--) *a++ = *b++;
    return d;
    }
extern "C" void* memmove(void* d, const void* s, size_t n)
    {
    unsigned char* a = (unsigned char*)d;
    const unsigned char* b = (const unsigned char*)s;
    if (a < b) { while (n--) *a++ = *b++; }
    else { a += n; b += n; while (n--) *--a = *--b; }
    return d;
    }
extern "C" void* memset(void* d, int c, size_t n)
    {
    unsigned char* a = (unsigned char*)d;
    while (n--) *a++ = (unsigned char)c;
    return d;
    }
extern "C" int memcmp(const void* a, const void* b, size_t n)
    {
    const unsigned char* x = (const unsigned char*)a;
    const unsigned char* y = (const unsigned char*)b;
    while (n--) { if (*x != *y) return *x - *y; ++x; ++y; }
    return 0;
    }
extern "C" void memclr(void* d, size_t n) { memset(d, 0, n); }
// Genuine 4-arg EUSER memcompare (e32cmn.h:53 / mem.cpp:147): compare
// Min(aLeftLen,aRightLen) bytes and return the first signed difference, or
// aLeftLen-aRightLen on tie.  The old 3-arg shim misread the args, so for two
// identical 11-byte descriptors it returned left[0]-0xF0 = -157, making
// Mem::Compare report unequal for exact name matches (WSERV INI KErrNotFound).
extern "C" int memcompare(const unsigned char* aLeft, int aLeftLen, const unsigned char* aRight, int aRightLen)
    {
    int n = aLeftLen < aRightLen ? aLeftLen : aRightLen;
    while (n--) { if (*aLeft != *aRight) return *aLeft - *aRight; ++aLeft; ++aRight; }
    return aLeftLen - aRightLen;
    }

// No C++ runtime in the port images; the ABI symbols must still resolve.
extern "C" void __cxa_pure_virtual() {}
extern "C" int __cxa_atexit(void (*)(void*), void*, void*) { return 0; }
extern "C" void __cxa_finalize(void*) {}

// Allocator occupancy for the port's own diagnostics / future sizing.
extern "C" unsigned LocalfsHeapUsed() { return sUsed; }
