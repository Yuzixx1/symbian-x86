// MediatorCommandInitiator.h / MediatorEventConsumer.h /
// MediatorEventProvider.h / MediatorDomainUIDs.h -- PORT SUBSTITUTE
// (genuine/eikdlg/imports/inc).  The Mediator Server component is not in this
// workspace's package set; EikStd's AknMediatorFacade.cpp (dlgsrc) is compiled
// against the genuine secondary-display API surface its calls show:
//   CMediatorCommandInitiator::NewL(MMediatorCommandResponseObserver*),
//   IssueCommand(domain, category, commandId, TVersion, data),
//   CancelCommand(domain, category, commandId),
//   CMediatorEventConsumer::SubscribeEvent/UnsubscribeEvent(domain, cat, id),
//   CMediatorEventProvider::RaiseEvent(domain, category, eventId, TVersion,
//   data)  (non-L, the pre-Symbian^3 spelling).
// Observer interfaces carry the genuine (TUid aDomain, TUid aCategory,
// TInt aEventId, const TDesC8& aData) shape AknMediatorFacade.h overrides.
// All bodies are link stubs: no mediator server exists in the port.
#ifndef __AK_EIKDLG_MEDIATOR_SUBSTITUTE_H__
#define __AK_EIKDLG_MEDIATOR_SUBSTITUTE_H__

#include <e32base.h>
#include <s32mem.h>

const TUid KMediatorSecondaryDisplayDomain = { 0x10282703 };
const TUid KMediatorSecondaryDisplayEventCoverUI = { 0x00000001 };
const TInt KMediatorSecondaryDisplayCommandAddData = 0;
const TInt KMediatorSecondaryDisplayCommandRemoveData = 1;

class MMediatorEventObserver
    {
public:
    virtual void MediatorEventL(TUid aDomain,
                                TUid aCategory,
                                TInt aEventId,
                                const TDesC8& aData) = 0;
protected:
    ~MMediatorEventObserver() {}
    };

class MMediatorCommandResponseObserver
    {
public:
    virtual void CommandResponseL(TUid aDomain,
                                  TUid aCategory,
                                  TInt aCommandId,
                                  TInt aStatus,
                                  const TDesC8& aData) = 0;
protected:
    ~MMediatorCommandResponseObserver() {}
    };

class MMediatorEventConsumer
    {
public:
    virtual void EventL(TUid aDomain,
                        TUid aCategory,
                        TInt aEventId,
                        const TDesC8& aEventData) = 0;
protected:
    ~MMediatorEventConsumer() {}
    };

class CMediatorCommandInitiator : public CBase
    {
public:
    IMPORT_C static CMediatorCommandInitiator* NewL(
        MMediatorCommandResponseObserver* aObserver);
    IMPORT_C ~CMediatorCommandInitiator();
    IMPORT_C void IssueCommand(const TUid& aDomain, const TUid& aCategory,
                               TInt aCommandId, TVersion aVersion,
                               const TDesC8& aData);
    IMPORT_C void CancelCommand(const TUid& aDomain, const TUid& aCategory,
                                TInt aCommandId);
    };

class CMediatorEventConsumer : public CBase
    {
public:
    IMPORT_C static CMediatorEventConsumer* NewL(
        MMediatorEventObserver* aObserver);
    IMPORT_C ~CMediatorEventConsumer();
    IMPORT_C void SubscribeEvent(const TUid& aDomain, const TUid& aCategory,
                                 TInt aEventId, TVersion aVersion);
    IMPORT_C void UnsubscribeEvent(const TUid& aDomain, const TUid& aCategory,
                                   TInt aEventId);
    };

class CMediatorEventProvider : public CBase
    {
public:
    IMPORT_C static CMediatorEventProvider* NewL();
    IMPORT_C ~CMediatorEventProvider();
    IMPORT_C void RaiseEvent(const TUid& aDomain, const TUid& aCategory,
                             TInt aEventId, TVersion aVersion,
                             const TDesC8& aData);
    };

#endif // __AK_EIKDLG_MEDIATOR_SUBSTITUTE_H__
