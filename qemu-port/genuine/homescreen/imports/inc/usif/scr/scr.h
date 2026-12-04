// usif/scr/scr.h -- PORT SUBSTITUTE.
//
// The genuine Software Component Registry (SCR) client is not in this
// workspace.  CCaSrv only declares the handle and calls Connect()/Close();
// software-registry scanning stays inert in this port.
#ifndef __HS_USIF_SCR_SCR_H__
#define __HS_USIF_SCR_SCR_H__

#include <e32base.h>

namespace Usif
    {
    NONSHARABLE_CLASS( RSoftwareComponentRegistry )
        {
    public:
        IMPORT_C TInt Connect();
        IMPORT_C void Close();
        };
    }

#endif // __HS_USIF_SCR_SCR_H__
