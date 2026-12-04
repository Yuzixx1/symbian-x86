// hb/hbcore/hbdevicedialogsymbian.h -- PORT GLUE, not upstream source.
//
// The Orbit/Hb device-dialog headers are not part of this workspace's
// package set, but EIKSRVUI.CPP's ShowNotificationDialog() uses the API.
// Declaration-only port glue matching the genuine Orbit signatures
// (hbcore device dialog Symbian API); bodies are link stubs -- the
// notification dialog never shows on this port.
#ifndef __HB_HBCORE_HBDEVICEDIALOGSYMBIAN_H_STUB__
#define __HB_HBCORE_HBDEVICEDIALOGSYMBIAN_H_STUB__

#include <e32std.h>
#include <e32base.h>

class CHbSymbianVariantMap;

/** Client interface to the Hb device dialog server (Orbit). */
NONSHARABLE_CLASS(CHbDeviceDialogSymbian) : public CBase
    {
public:
    /** Server-startup flags. */
    enum TFlags
        {
        EASyncServerStartup = 2,
        };
    IMPORT_C static CHbDeviceDialogSymbian* NewL(TInt aFlags);
    IMPORT_C static CHbDeviceDialogSymbian* NewLC(TInt aFlags);
    ~CHbDeviceDialogSymbian();
    IMPORT_C TInt Show(const TDesC& aDeviceDialogType,
                       CHbSymbianVariantMap& aParameters);
    IMPORT_C TInt Show(const TDesC& aDeviceDialogType,
                       CHbSymbianVariantMap& aParameters,
                       TRequestStatus& aStatus);
private:
    CHbDeviceDialogSymbian();
    };

#endif
