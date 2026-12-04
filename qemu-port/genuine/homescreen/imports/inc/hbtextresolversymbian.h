// hbtextresolversymbian.h -- PORT SUBSTITUTE for genuine/homescreen.
//
// The genuine HbTextResolverSymbian lives in the HB (Orbit) component, which
// is not in this workspace.  This substitute declares exactly the surface the
// unmodified contentstorage sources use; the bodies are port glue in
// genuine/homescreen/imports/.
#ifndef __HS_HBTEXTRESOLVERSYMBIAN_H__
#define __HS_HBTEXTRESOLVERSYMBIAN_H__

#include <e32std.h>

class HbTextResolverSymbian
    {
public:
    IMPORT_C static TBool Init(const TDesC& aFilename, const TDesC& aPath);
    IMPORT_C static HBufC* LoadLC(const TDesC& aStringId);
    };

#endif // __HS_HBTEXTRESOLVERSYMBIAN_H__
