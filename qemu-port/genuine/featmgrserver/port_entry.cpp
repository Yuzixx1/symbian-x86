// port_entry.cpp -- the x86 port's entry symbol for FEATMGRSERVER.EXE.
//
// The genuine server entry is E32Main() in src/serverexe/featmgrstartup.cpp; the
// reference image's CRTL startup calls it.  This port's loader enters through
// qemu-port/user/start.S, which calls app_main(), so that is the only thing this
// file adds: a one-line trampoline, the same shape genuine/ecom/port_entry.cpp
// and genuine/efile/efile_glue.cpp use for the other ported servers.  Nothing
// about the server's construction changes.
extern int E32Main();

extern "C" int app_main(void)
	{
	return E32Main();
	}
