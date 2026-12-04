/* usif/sif/sifnotification.h -- PORT SUBSTITUTE (owned by
 * genuine/casoftwareregistry): the SIF operation-notification client the
 * unmodified caprogresscanner sources use.  The genuine SIF notifier
 * (ossrv usif) is absent from this workspace; CSifOperationsNotifier::NewL
 * allocates an inert notifier (never leaves) so the genuine ConstructL
 * destructor path stays safe, and fails closed from there on.  Bodies live
 * in imports/scr_stubs.cpp. */
#ifndef __CASOFTWAREREGISTRY_USIF_SIF_SIFNOTIFICATION_H__
#define __CASOFTWAREREGISTRY_USIF_SIF_SIFNOTIFICATION_H__

#include <e32base.h>
#include <usif/sif/sifcommon.h>

namespace Usif
    {
    NONSHARABLE_CLASS( MSifOperationsHandler )
        {
    public:
        virtual void StartOperationHandler( TUint aKey,
                const CSifOperationStartData& aStartData ) = 0;
        virtual void EndOperationHandler(
                const CSifOperationEndData& aEndData ) = 0;
        virtual void ProgressOperationHandler(
                const CSifOperationProgressData& aProgressData ) = 0;
    protected:
        virtual ~MSifOperationsHandler() {}
        };

    NONSHARABLE_CLASS( CSifOperationsNotifier ) : public CBase
        {
    public:
        static IMPORT_C CSifOperationsNotifier* NewL(
                MSifOperationsHandler& aHandler);
        IMPORT_C ~CSifOperationsNotifier();
        IMPORT_C void SubscribeL( TUint aKey, TBool aNotif );
        IMPORT_C void CancelSubscribeL( TUint aKey );
    private:
        CSifOperationsNotifier( MSifOperationsHandler& aHandler );
        MSifOperationsHandler& iHandler;
        };
    }

#endif // __CASOFTWAREREGISTRY_USIF_SIF_SIFNOTIFICATION_H__
