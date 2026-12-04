// shims.cpp -- the freestanding-runtime symbols the genuine stdplugin needs
// that EUSER's x86-GCC export list does not carry.
//
// Same rationale as genuine/wserv/imports/port_shims.cpp (that file is
// compiled into WSERV.E32, so this plugin carries its own copy): g++ emits
// `operator delete(void*, unsigned int)` for the deleting destructors in the
// genuine sources.  There is no C++ runtime here (freestanding image, no
// libstdc++), so it forwards to the genuine EUSER heap (User::Free), which
// bx86gcc/euseru.def exports.  Nothing else is reimplemented: every other
// symbol the plugin references is a genuine provider ordinal (euser,
// wsgraphicdrawer, bitgdi).
#include <e32std.h>
#include <e32base.h>

void operator delete(void* aPtr, unsigned int)
	{
	User::Free(aPtr);
	}

void* operator new(unsigned int aSize)
	{
	TAny* p = User::Alloc((TInt)aSize);
	if (!p)
		User::Leave(KErrNoMemory);
	return p;
	}

void* operator new[](unsigned int aSize)
	{
	TAny* p = User::Alloc((TInt)aSize);
	if (!p)
		User::Leave(KErrNoMemory);
	return p;
	}
