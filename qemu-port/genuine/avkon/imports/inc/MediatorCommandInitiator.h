// MediatorCommandInitiator.h / MediatorEventConsumer.h /
// MediatorEventProvider.h / MediatorDomainUIDs.h -- PORT SUBSTITUTE
// (genuine/avkon/imports/inc).  The Mediator Server component is not in this
// workspace's package set; AvKon's use is CAknMediatorFacade's cover-display
// publish (AknsMediatorFacade consumers in AvKon/EikStd).  The domain/event
// UID values are not recoverable from this tree -- the substitute constants
// are placeholders, honest-failure in the stubs.
#ifndef __AK_MEDIATOR_SUBSTITUTE_H__
#define __AK_MEDIATOR_SUBSTITUTE_H__

#include <e32base.h>
#include <s32mem.h>

const TUid KMediatorSecondaryDisplayDomain = { 0x10282703 };
const TUid KMediatorSecondaryDisplayEventCoverUI = { 0x00000001 };
const TInt KMediatorSecondaryDisplayCommandAddData = 0;
const TInt KMediatorSecondaryDisplayCommandRemoveData = 1;

class MMediatorEventObserver
    {
public:
    virtual void MediatorEventL(const TUid& aDomain,
                                const TUid& aEventId,
                                const TDesC8& aEventData) = 0;
protected:
    virtual ~MMediatorEventObserver();
    };

class MMediatorCommandResponseObserver
    {
public:
    virtual void CommandResponseL(const TUid& aDomain,
                                  const TUid& aEventId,
                                  TInt aOpCode,
                                  const TDesC8& aResponse,
                                  TInt aResult) = 0;
protected:
    virtual ~MMediatorCommandResponseObserver();
    };

class MMediatorEventConsumer
    {
public:
    virtual void EventL(const TUid& aDomain,
                        const TUid& aEventId,
                        const TDesC8& aEventData) = 0;
protected:
    virtual ~MMediatorEventConsumer();
    };

class CMediatorCommandInitiator : public CBase
    {
public:
    IMPORT_C static CMediatorCommandInitiator* NewL(
        MMediatorEventObserver* aObserver);
    IMPORT_C ~CMediatorCommandInitiator();
    IMPORT_C void IssueCommand(const TUid& aDomain, const TUid& aEventId,
                               const TDesC8& aData);
    IMPORT_C void CancelCommand(const TUid& aDomain, const TUid& aEventId);
    IMPORT_C void RegisterCommandL(const TUid& aDomain, const TUid& aEventId,
                                   TInt aOpCode);
    IMPORT_C void UnregisterCommandL(const TUid& aDomain,
                                     const TUid& aEventId, TInt aOpCode);
    };

class CMediatorEventProvider : public CBase
    {
public:
    IMPORT_C static CMediatorEventProvider* NewL();
    IMPORT_C ~CMediatorEventProvider();
    IMPORT_C void RaiseEventL(const TUid& aDomain, const TUid& aEventId,
                              const TDesC8& aEventData);
    IMPORT_C void RegisterEventL(const TUid& aDomain, const TUid& aEventId);
    IMPORT_C void UnregisterEventL(const TUid& aDomain, const TUid& aEventId);
    };

#endif // __AK_MEDIATOR_SUBSTITUTE_H__
