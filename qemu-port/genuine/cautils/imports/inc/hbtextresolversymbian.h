/* hbtextresolversymbian.h -- PORT SUBSTITUTE for the Hb (Orbit) text
 * resolver, genuinely absent from this workspace (no mw.hb clone; verified
 * by find over upstream-symbian).  Same shape as the
 * genuine/casoftwareregistry/imports/inc substitute: declares exactly the
 * surface the unmodified genuine cautils.cpp calls; the body is port glue
 * in imports/hb_stubs.cpp.  The genuine source is never rewritten. */
#ifndef __CAUTILS_HBTEXTRESOLVERSYMBIAN_H__
#define __CAUTILS_HBTEXTRESOLVERSYMBIAN_H__

#include <e32std.h>

class HbTextResolverSymbian
    {
public:
    IMPORT_C static TBool Init(const TDesC& aFilename, const TDesC& aPath);
    IMPORT_C static HBufC* LoadLC(const TDesC& aStringId);
    };

#endif // __CAUTILS_HBTEXTRESOLVERSYMBIAN_H__
