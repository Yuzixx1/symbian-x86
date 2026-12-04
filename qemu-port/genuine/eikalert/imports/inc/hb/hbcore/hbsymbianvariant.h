// hb/hbcore/hbsymbianvariant.h -- PORT GLUE, not upstream source.
//
// The Orbit/Hb device-dialog headers are not part of this workspace's
// package set, but EIKSRVUI.CPP's ShowNotificationDialog() uses the API.
// Declaration-only port glue matching the genuine Orbit signatures
// (hbcore device dialog Symbian API); bodies are link stubs -- the
// notification dialog never shows on this port.
#ifndef __HB_HBCORE_HBSYMBIANVARIANT_H_STUB__
#define __HB_HBCORE_HBSYMBIANVARIANT_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Variant value wrapper for Hb device dialogs (Orbit). */
NONSHARABLE_CLASS(CHbSymbianVariant) : public CBase
    {
public:
    /** Variant types (subset used by the classicui sources). */
    enum TType
        {
        EInt,
        EDes,
        };
    IMPORT_C static CHbSymbianVariant* NewL(TAny* aValue, TType aType);
    IMPORT_C static CHbSymbianVariant* NewLC(TAny* aValue, TType aType);
    ~CHbSymbianVariant();
private:
    CHbSymbianVariant();
    };

/** Map of string keys to variants for Hb device dialogs (Orbit). */
NONSHARABLE_CLASS(CHbSymbianVariantMap) : public CBase
    {
public:
    IMPORT_C static CHbSymbianVariantMap* NewL();
    IMPORT_C static CHbSymbianVariantMap* NewLC();
    ~CHbSymbianVariantMap();
    IMPORT_C TBool Add(const TDesC& aKey, CHbSymbianVariant* aVariant);
private:
    CHbSymbianVariantMap();
    };

#endif
