// port_shims.cpp -- x86/PC port glue for the genuine AVKON build.
// PORT GLUE, not Symbian source.
//
// E32MissingExportTrap is the target of the generated trap stubs for genuine
// export slots this tree cannot implement (see obj/avkon_traps.json); it
// panics with the ordinal asked for, the same contract
// genuine/aplist/imports/port_shims.cpp serves for the APLIST/APSERV build.
// (The port heap arena and Dll::Tls shims live in the aplist image; AVKON's
// operator new/delete resolve through the same mechanism, and only
// operator delete(void*, unsigned int) lands in the generated fallback
// stubs, which is recorded in obj/avkon_stubs.json.)
#include <e32std.h>
#include <e32base.h>

_LIT(KE32MissingExportCategory, "E32MissingExport");

extern "C" void E32MissingExportTrap(TInt aOrdinal)
	{
	User::Panic(KE32MissingExportCategory, aOrdinal);
	}
