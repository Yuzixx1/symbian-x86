/* hbtextresolversymbian.h -- PORT SUBSTITUTE for the Hb (Orbit) text
 * resolver, genuinely absent from this workspace.  Same shape as the
 * genuine/homescreen substitute: declares exactly the surface the unmodified
 * sources call; bodies are port glue in imports/hb_stubs.cpp. */
#ifndef __CASOFTWAREREGISTRY_HBTEXTRESOLVERSYMBIAN_H__
#define __CASOFTWAREREGISTRY_HBTEXTRESOLVERSYMBIAN_H__

#include <e32std.h>

class HbTextResolverSymbian
    {
public:
    IMPORT_C static TBool Init(const TDesC& aFilename, const TDesC& aPath);
    IMPORT_C static HBufC* LoadLC(const TDesC& aStringId);
    };

#endif // __CASOFTWAREREGISTRY_HBTEXTRESOLVERSYMBIAN_H__
