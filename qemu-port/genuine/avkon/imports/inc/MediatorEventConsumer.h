// MediatorEventConsumer.h -- PORT SUBSTITUTE; combined mediator surface in
// MediatorCommandInitiator.h, plus the consumer class AvKon uses.
#ifndef __AK_MEDIATOR_EVENT_CONSUMER_SUBSTITUTE_H__
#define __AK_MEDIATOR_EVENT_CONSUMER_SUBSTITUTE_H__
#include <MediatorCommandInitiator.h>
class CMediatorEventConsumer : public CBase
    {
public:
    IMPORT_C static CMediatorEventConsumer* NewL(
        MMediatorEventObserver* aObserver);
    IMPORT_C ~CMediatorEventConsumer();
    IMPORT_C void RegisterEventL(const TUid& aDomain, const TUid& aEventId);
    IMPORT_C void UnregisterEventL(const TUid& aDomain, const TUid& aEventId);
    };
#endif
