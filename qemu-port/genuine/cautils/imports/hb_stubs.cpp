// hb_stubs.cpp -- fail-closed body for the genuinely absent Hb (Orbit) text
// resolver surface the unmodified genuine cautils.cpp calls
// (MenuUtils::InitTextResolverSymbianL -> HbTextResolverSymbian::Init).
// No resource file exists to open, so Init fails closed with EFalse: the
// genuine caller then falls through to its own drive-scan path, which is
// genuine code compiled unmodified.  No import provider may carry this
// surface (hb is absent from the workspace).
#include <e32std.h>
#include <hbtextresolversymbian.h>

TBool HbTextResolverSymbian::Init(const TDesC& /*aFilename*/,
        const TDesC& /*aPath*/)
    {
    return EFalse;      // no resource file exists to open
    }

HBufC* HbTextResolverSymbian::LoadLC(const TDesC& /*aStringId*/)
    {
    // Empty string on the cleanup stack (the genuine callers pop it).
    HBufC* empty = HBufC::NewLC(0);
    return empty;
    }
