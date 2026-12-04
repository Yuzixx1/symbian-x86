// port_entry.cpp -- the x86 port's entry symbol for CENTRALREPOSITORYSRV.
//
// The genuine server entry is E32Main() in cenrepsrv/main.cpp; the reference
// image's CRTL startup runs the image's C++ static initialisers and then calls
// it.  This port's loader enters through qemu-port/user/start.S, which calls
// app_main(), so that is what this file supplies: the startup the CRTL would
// have done (run the constructors link_exe_centralrepo.ld keeps in .data, the
// same shape genuine/ecom/port_entry.cpp uses), then the genuine entry.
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
	// Count first, so the marker survives a constructor that faults.
	int count = 0;
	void (**f)(void) = &__init_array_start;
	for (; f < &__init_array_end; ++f)
		if (*f)
			++count;
	RDebug::Printf("[CENREPDIAG] static constructors=%d\r\n", count);

	for (f = &__init_array_start; f < &__init_array_end; ++f)
		if (*f)
			(*f)();
	return E32Main();
	}
