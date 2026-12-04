// ssm_stubs.cpp -- PORT GLUE, not Symbian source.
//
// Bodies for the SSM client surface the unmodified hsapplicationlauncher
// sources use (RSsmStateAwareSession, TSsmState).  The genuine SSM package
// (systemstatemgmt, with ssmcmn.lib's server and its eabi .def) is not in
// this workspace, so there is no provider to import against positionally --
// these bodies are declared in imports/inc/ssm/ substitutes and fail closed:
// Connect() succeeds, no state-notification request ever completes, State()
// reports a zero state whose MainState() is never ESsmShutdown.  No SSM
// logic is invented; a genuine SSM provider replaces these bodies.

#include <ssm/ssmstateawaresession.h>

TSsmState::TSsmState()
    : iMainState(0), iSubState(0)
    {
    }

TUint16 TSsmState::MainState() const
    {
    return iMainState;
    }

TUint16 TSsmState::SubState() const
    {
    return iSubState;
    }

RSsmStateAwareSession::RSsmStateAwareSession()
    : iDomain(TUid::Null()), iRequestOutstanding(EFalse)
    {
    }

TInt RSsmStateAwareSession::Connect(TUid aDomain)
    {
    iDomain = aDomain;
    return KErrNone;
    }

void RSsmStateAwareSession::Close()
    {
    iDomain = TUid::Null();
    iRequestOutstanding = EFalse;
    }

void RSsmStateAwareSession::RequestStateNotification(TRequestStatus& aStatus)
    {
    // No SSM server in this workspace: the request stays pending forever.
    iRequestOutstanding = ETrue;
    aStatus = KRequestPending;
    }

TSsmState RSsmStateAwareSession::State() const
    {
    return TSsmState();
    }

void RSsmStateAwareSession::AcknowledgeAndRequestStateNotification(
        TInt /*aError*/, TRequestStatus& aStatus)
    {
    iRequestOutstanding = ETrue;
    aStatus = KRequestPending;
    }

void RSsmStateAwareSession::AcknowledgeStateNotification(TInt /*aError*/)
    {
    }

void RSsmStateAwareSession::RequestStateNotificationCancel()
    {
    iRequestOutstanding = EFalse;
    }
