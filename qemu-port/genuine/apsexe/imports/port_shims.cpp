// port_shims.cpp -- the x86 port's entry glue for APSEXE.EXE.
//
// The genuine launcher's entry is E32Main() in apsexe/APSMAIN.CPP
// (`return ApaServThreadStart();`); the reference image's CRTL startup calls
// it.  This port's loader enters through qemu-port/user/start.S, which calls
// app_main(), so that is the only thing this file adds: a one-line trampoline,
// the same shape ecom/port_entry.cpp uses for ECOMSERVER and
// efile/efile_glue.cpp for the file server.  APSMAIN.CPP itself compiles
// unmodified -- inc/APASVST.H (which declares ApaServThreadStart) is upstream,
// and no other glue symbol is needed by this launcher.
extern int E32Main();

extern "C" int app_main(void)
	{
	return E32Main();
	}
