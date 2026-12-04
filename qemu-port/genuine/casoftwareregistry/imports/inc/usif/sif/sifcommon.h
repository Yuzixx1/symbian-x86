/* usif/sif/sifcommon.h -- PORT SUBSTITUTE (owned by
 * genuine/casoftwareregistry): the SIF operation data types the unmodified
 * caprogresscanner sources use.  The genuine SIF server is absent from this
 * workspace; every body lives in imports/scr_stubs.cpp and fails closed. */
#ifndef __CASOFTWAREREGISTRY_USIF_SIF_SIFCOMMON_H__
#define __CASOFTWAREREGISTRY_USIF_SIF_SIFCOMMON_H__

#include <e32base.h>

namespace Usif
    {
    enum TUsifOperationPhase
        {
        ESetup = 0,
        EUninstalling,
        EInstalling,
        EFinished
        };

    NONSHARABLE_CLASS( CSifOperationStartData ) : public CBase
        {
    public:
        IMPORT_C TUint Key() const;
        IMPORT_C TUsifOperationPhase OperationPhase() const;
        IMPORT_C const TDesC& GlobalComponentId() const;
        IMPORT_C const TDesC& SoftwareType() const;
        };

    NONSHARABLE_CLASS( CSifOperationEndData ) : public CBase
        {
    public:
        IMPORT_C TUint Key() const;
        IMPORT_C TInt ErrorCode() const;
        };

    NONSHARABLE_CLASS( CSifOperationProgressData ) : public CBase
        {
    public:
        IMPORT_C TUint Key() const;
        IMPORT_C TUsifOperationPhase Phase() const;
        IMPORT_C TInt CurrentProgess() const;
        IMPORT_C TInt Total() const;
        };
    }

#endif // __CASOFTWAREREGISTRY_USIF_SIF_SIFCOMMON_H__
