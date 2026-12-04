// touchfeedbackadaptation.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).
// The Touch Feedback Adaptation interface is not in this workspace package
// set; AvKon includes it for the MTouchFeedbackAdaptation observer hooks.
#ifndef __AK_TOUCHFEEDBACKADAPTATION_SUBSTITUTE_H__
#define __AK_TOUCHFEEDBACKADAPTATION_SUBSTITUTE_H__
#include <e32std.h>
#include <coecobs.h>
#include <touchfeedback.h>
class MTouchFeedbackAdaptation
    {
public:
    virtual void FeedbackChanged(TInt aLogicalFeedback,
                                 TTouchEventType aEvent) = 0;
    virtual ~MTouchFeedbackAdaptation() {}
    };

// Concrete adaptation front-end (Nokia-internal class, no header anywhere in
// this workspace). CAknAppUiBaseExtension holds one, constructs it with
// NewL() and drives LayoutChanged(); MopSupplyObject also hands it out as an
// MCoeControlStateObserver. NewL() returns NULL here (no adaptation backend
// in this port), so every use is behind a null check; the methods are inline
// no-ops so no stub symbols are needed.
class CTouchFeedbackAdaptation : public CBase,
                                 public MTouchFeedbackAdaptation,
                                 public MCoeControlStateObserver
    {
public:
    static CTouchFeedbackAdaptation* NewL()
        { return NULL; }
    void LayoutChanged()
        {}
    TInt HandleControlStateChange(CCoeControl* aControl,
                                  MCoeControlStateObserver::TCoeState aState)
        { return KErrNone; }
    };
#endif
