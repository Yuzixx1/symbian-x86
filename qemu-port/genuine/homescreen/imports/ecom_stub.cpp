// ecom_stub.cpp -- PORT GLUE for the genuine homescreen content server build.
//
// REComSession bodies the compiled-in casrvplugin.inl references.  The stubs
// fail closed: listing yields no implementations (no ECom server, no scanner
// plugins), DestroyedImplementation is a no-op.
#include <e32std.h>
#include <ecom/ecom.h>

extern "C" void E32MissingExportTrap(TInt aOrdinal);

EXPORT_C void REComSession::DestroyedImplementation(TUid /*aKey*/)
    {
    }

EXPORT_C void REComSession::ListImplementationsL(TUid /*aInterfaceUid*/,
        RImplInfoPtrArray& /*aImplementationArray*/)
    {
    User::Leave(KErrNotSupported);
    }

EXPORT_C void REComSession::FinalClose() {}
