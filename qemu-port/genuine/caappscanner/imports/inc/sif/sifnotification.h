// sifnotification.h -- PORT SUBSTITUTE for the SIF operations notification
// surface used by CCaInstallNotifier (Start/End/Progress handlers).  The real
// SIF client is not in this workspace.
#ifndef __HS_USIF_SIF_SIFNOTIFICATION_H__
#define __HS_USIF_SIF_SIFNOTIFICATION_H__

#include <e32base.h>

namespace Usif
    {
    struct CSifOperationStartData
        {
        IMPORT_C const TDesC16& SoftwareType() const;
        };

    struct CSifOperationProgressData
        {
        };

    struct CSifOperationEndData
        {
        IMPORT_C TInt ErrorCode() const;
        };

    NONSHARABLE_CLASS( MSifOperationsHandler )
        {
    public:
        virtual void StartOperationHandler(TUint aKey,
                const CSifOperationStartData& aStartData) = 0;
        virtual void EndOperationHandler(
                const CSifOperationEndData& aEndData) = 0;
        virtual void ProgressOperationHandler(
                const CSifOperationProgressData& aProgressData) = 0;
        virtual ~MSifOperationsHandler() {}
        };

    NONSHARABLE_CLASS( CSifOperationsNotifier ) : public CBase
        {
    public:
        IMPORT_C static CSifOperationsNotifier* NewL(
                MSifOperationsHandler& aHandler);
        IMPORT_C ~CSifOperationsNotifier();
        IMPORT_C void SubscribeL(TUint aKey, TBool aImmediate);
        IMPORT_C void CancelSubscribeL(TUint aKey);
        };
    }

#endif // __HS_USIF_SIF_SIFNOTIFICATION_H__
