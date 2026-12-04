/* ssmstateawaresession.h -- PORT SUBSTITUTE for <ssm/ssmstateawaresession.h>.
 *
 * The genuine SSM package is not in this workspace (no source, no headers,
 * no eabi .def), so the client surface the unmodified hsshutdownmonitor.cpp
 * uses is declared here and bodied fail-closed in ../../ssm_stubs.cpp:
 * Connect() succeeds but no request ever completes, because with no SSM
 * server there is no state to report.  No SSM logic is invented.
 */
#ifndef __SSM_STATEAWARESESSION_H__
#define __SSM_STATEAWARESESSION_H__

#include <e32std.h>
#include <e32base.h>
#include <ssm/ssmstate.h>

class RSsmStateAwareSession
    {
public:
    IMPORT_C RSsmStateAwareSession();
    IMPORT_C TInt Connect(TUid aDomain);
    IMPORT_C void Close();
    IMPORT_C void RequestStateNotification(TRequestStatus& aStatus);
    IMPORT_C TSsmState State() const;
    IMPORT_C void AcknowledgeAndRequestStateNotification(TInt aError,
            TRequestStatus& aStatus);
    IMPORT_C void AcknowledgeStateNotification(TInt aError);
    IMPORT_C void RequestStateNotificationCancel();
private:
    TUid iDomain;
    TBool iRequestOutstanding;
    };

#endif // __SSM_STATEAWARESESSION_H__
