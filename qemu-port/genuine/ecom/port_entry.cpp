// port_entry.cpp -- the x86 port's entry symbol for ECOMSERVER.E32.
//
// The genuine server entry is E32Main() in EComServerStart.cpp; the reference
// image's CRTL startup runs the image's C++ static initialisers and then calls
// it.  This port's loader enters through qemu-port/user/start.S, which calls
// app_main(), so that is what this file supplies: the startup the CRTL would
// have done (run the constructors link_exe_ecom.ld keeps in .data, the same
// shape genuine/ewsrv/ewsrv_glue.cpp and genuine/wserv/wserv_glue.cpp use),
// then the genuine entry.
//
// Running them is not optional: RDowngradePath::iCurrentLanguage is a static
// C++ object and its constructor is the only thing that sizes its RArray.
// Skipped, the server reaches RDowngradePath with a zeroed RArray and
// RArrayBase::Grow() divides by the zero iEntrySize -- #DE inside EUSER.
#include <e32debug.h>

extern int E32Main();

// The static constructor array, bracketed by link_exe_ecom.ld inside .data.
extern "C" void (*__init_array_start)(void);
extern "C" void (*__init_array_end)(void);

extern "C" int app_main(void)
	{
	// Count first, so the marker survives a constructor that faults.
	int count = 0;
	void (**f)(void) = &__init_array_start;
	for (; f < &__init_array_end; ++f)
		if (*f)
			++count;
	RDebug::Printf("[ECOMDIAG] static constructors=%d\r\n", count);

	for (f = &__init_array_start; f < &__init_array_end; ++f)
		if (*f)
			(*f)();
	return E32Main();
	}
