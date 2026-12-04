// port_entry.cpp -- the x86 port's entry symbol for CENTRALREPOSITORYSRV.
//
// The genuine server entry is E32Main() in cenrepsrv/main.cpp; the reference
// image's CRTL startup runs the image's C++ static initialisers and then calls
// it.  This port's loader enters through qemu-port/user/start.S, whose _start
// now runs the constructors itself (the weak __init_array_start/
// __init_array_end walk, the port-wide app-entry mechanism), then calls
// app_main(), so this file no longer runs them -- only counts them.
//
// Running them is not optional: TServerResources::iOwnerIdLookUpTable
// (srvres.h) is a static RArray and its constructor is the only thing that
// sizes it.  Skipped, the server reaches AddOwnerIdLookupMapping with a
// zeroed RArray and RArrayBase::Grow() divides by the zero iEntrySize --
// #DE inside EUSER.
#include <e32debug.h>

extern int E32Main();

// The static constructor array, bracketed by link_exe_centralrepo.ld inside
// .data.  They are defined here as null placeholders because
// build_centralrepo.py resolves every undefined object symbol against a
// provider .def BEFORE the first link (unlike ecom's build, which
// auto-stubs unknowns); the linker script's assignment overrides these
// definitions with the real array bounds.
extern "C" void (*__init_array_start)(void) = 0;
extern "C" void (*__init_array_end)(void) = 0;

extern "C" int app_main(void)
	{
	// Count only (no calls): start.S already ran the constructors.
	int count = 0;
	void (**f)(void) = &__init_array_start;
	for (; f < &__init_array_end; ++f)
		if (*f)
			++count;
	RDebug::Printf("[CENREPDIAG] static constructors=%d\r\n", count);
	return E32Main();
	}
