// port_glue.cpp -- the ONLY non-upstream code in ELOCAL.FSY.
//
// The genuine FAT16 file system in kernelhwsrv/fileserver/sfat uses global C++
// array allocation (new[]/delete[] appear in sl_file.cpp, sl_fmt.cpp,
// fat_table.cpp, ram_fat_table.cpp, sl_cache.cpp, sl_check.cpp,
// sl_dir_cache.cpp).  Symbian declares the non-array operators on CBase and
// compiles them inline to User::AllocZ/User::Free (e32base.inl:36), but the
// global new[]/delete[] pair has no definition in any image, so the file system
// needs one here.  It is an ABI symbol, not a file-system operation.
//
// Fail-closed: allocation goes straight to genuine EUSER (User::Alloc, ordinal
// 646) and returns NULL when the heap cannot serve it, exactly like
// CBase::operator new; nothing is served from a private pool or a fake static
// buffer, so an out-of-memory condition reaches the genuine leave/NULL handling
// in the FSY.  Free returns the block to the process heap with User::Free
// (ordinal 644).
//
// Nothing else is provided here.  The memory helpers the sources use (memcpy,
// memmove, memset, memclr, memcompare) are genuine EUSER exports (ordinals
// 1951-1955) and __cxa_pure_virtual is EUSER ordinal 2196, so all of them are
// real imports rather than local copies.
#include <e32std.h>

TAny* operator new(TUint aSize) { return User::Alloc(aSize); }
TAny* operator new[](TUint aSize) { return User::Alloc(aSize); }
void operator delete(TAny* aPtr) { User::Free(aPtr); }
void operator delete[](TAny* aPtr) { User::Free(aPtr); }
void operator delete(TAny* aPtr, TUint) { User::Free(aPtr); }
void operator delete[](TAny* aPtr, TUint) { User::Free(aPtr); }
