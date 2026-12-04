// port_entry.cpp -- the x86 port's entry symbol for BAKSRVS.EXE.
//
// The genuine server entry is E32Main() in apputils/src/Baksrvs.cpp; the
// reference image's CRTL startup calls it.  This port's loader enters through
// qemu-port/user/start.S, which calls app_main(), so that is the only thing
// this file adds: a one-line trampoline, the same shape
// genuine/featmgrserver/port_entry.cpp and genuine/aknskinsrv/imports/
// aknskinsrvmain_glue.cpp use for the other ported servers.  Nothing about
// the server's construction changes.
extern int E32Main();

extern "C" int app_main(void)
	{
	return E32Main();
	}
