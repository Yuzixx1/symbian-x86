// touchfeedback.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc), not upstream
// source.  The TouchFeedback component is not in this workspace's package set;
// this declares exactly the API surface the genuine AvKon sources use, with
// port-local behaviour supplied by the link stubs (zero/no-op) and documented
// in qemu-port/genuine/avkon/README.md.
#ifndef __AK_TOUCHFEEDBACK_SUBSTITUTE_H__
#define __AK_TOUCHFEEDBACK_SUBSTITUTE_H__

#include <e32std.h>
#include <e32base.h>        // TTimeIntervalMicroSeconds32
#include <w32std.h>         // TPointerEvent
#include <coecntrl.h>       // CCoeControl

// TTouchFeedbackType is a bit set in the reference API (callers combine
// values with | and static_cast back to the enum).
enum TTouchFeedbackType
    {
    ETouchFeedbackNone          = 0x0000,
    ETouchFeedbackBasic         = 0x0001,
    ETouchFeedbackSensitive     = 0x0002,
    ETouchFeedbackBasicButton   = 0x0004,
    ETouchFeedbackSensitiveButton = 0x0008,
    ETouchFeedbackBasicItem     = 0x0010,
    ETouchFeedbackSensitiveItem = 0x0020,
    ETouchFeedbackEditor        = 0x0040,
    ETouchFeedbackPopUp         = 0x0080,
    ETouchFeedbackPopupOpen     = 0x0100,
    ETouchFeedbackPopupClose    = 0x0200,
    ETouchFeedbackBasicSlider   = 0x0400,
    ETouchFeedbackAudio         = 0x0800,
    ETouchFeedbackVibra         = 0x1000,
    ETouchFeedbackTextSelection = 0x2000,
    // EIKCOCTL selection-list feedback kinds (port-local bit values).
    ETouchFeedbackCheckbox        = 0x4000,
    ETouchFeedbackLineSelection   = 0x8000,
    ETouchFeedbackBlankSelection  = 0x10000,
    ETouchFeedbackEmptyLineSelection = 0x20000,
    };

enum TTouchEventType
    {
    ETouchEventStylusDown = 0,
    ETouchEventStylusDrag,
    ETouchEventStylusUp,
    ETouchEventDown,
    ETouchEventDrag,
    ETouchEventUp,
    };

// EIKMFNE spells a single logical feedback with this type name.
typedef TTouchFeedbackType TTouchLogicalFeedback;

// Continuous-feedback kinds (the TTouchContinuous* family).
enum TTouchContinuousFeedback
    {
    ETouchContinuousSmooth = 0x0001,
    ETouchContinuousSlider = 0x0002,
    };

// Feedback area ids are caller-chosen cookies; AvKon uses its own constants.
const TInt KAreaIdMain = 0;
const TInt KAreaIdRecent = 1;
const TInt KAreaIdTail = 2;

class CFeedbackSpec : public CBase
    {
public:
    IMPORT_C static CFeedbackSpec* New();
    virtual ~CFeedbackSpec();
    virtual void AddFeedback(TTouchEventType aType, TTouchFeedbackType aFeedback);
    virtual void AddFeedback(TTouchEventType aType, TTouchFeedbackType aFeedback,
                             TTouchFeedbackType aExtraFeedback);
    virtual void AddTouchPoint(const TPoint& aPoint);
    virtual void EnableAudioFeedback(TBool aEnable);
    virtual void EnableVibraFeedback(TBool aEnable);
    };

class MTouchFeedback
    {
public:
    IMPORT_C static MTouchFeedback* Instance();
    virtual ~MTouchFeedback();
    virtual void InstantFeedback(CCoeControl* aControl,
                                 TTouchFeedbackType aFeedback) = 0;
    virtual void InstantFeedback(TTouchFeedbackType aFeedback) = 0;
    virtual void InstantFeedback(CCoeControl* aControl,
                                 TTouchFeedbackType aFeedback,
                                 const TPointerEvent& aPointerEvent) = 0;
    virtual void InstantFeedback(CCoeControl* aControl,
                                 TTouchFeedbackType aFeedback,
                                 TTouchFeedbackType aExtraFeedback,
                                 const TPointerEvent& aPointerEvent) = 0;
    virtual void EnableFeedbackForControl(CCoeControl* aControl,
                                          TBool aEnable) = 0;
    virtual void EnableFeedbackForControl(CCoeControl* aControl,
                                          TBool aEnable,
                                          TBool aAllowFeedbackInDirtyRect) = 0;
    virtual void RemoveFeedbackForControl(CCoeControl* aControl) = 0;
    virtual void SetFeedbackArea(CCoeControl* aControl,
                                 TInt aAreaIndex,
                                 const TRect& aAreaRect,
                                 TTouchFeedbackType aFeedback) = 0;
    virtual void SetFeedbackArea(CCoeControl* aControl,
                                 TInt aAreaIndex,
                                 const TRect& aAreaRect,
                                 TTouchFeedbackType aFeedback,
                                 TTouchEventType aEvent) = 0;
    virtual void SetFeedbackArea(CCoeControl* aControl,
                                 TInt aAreaIndex,
                                 const TRect& aAreaRect,
                                 const CFeedbackSpec* aSpec) = 0;
    virtual void RemoveFeedbackArea(CCoeControl* aControl,
                                    TInt aAreaIndex) = 0;
    virtual void MoveFeedbackAreaToFirstPriority(CCoeControl* aControl,
                                                 TInt aAreaIndex) = 0;
    virtual void FlushRegistryUpdates() = 0;
    virtual void ChangeFeedbackArea(CCoeControl* aControl,
                                    TInt aAreaIndex,
                                    const TRect& aAreaRect) = 0;
    virtual void StartFeedback(CCoeControl* aControl,
                               TTouchContinuousFeedback aFeedback,
                               const TPoint* aPoint,
                               TInt aIntensity,
                               TUint32 aTimeout) = 0;
    virtual void StartFeedback(CCoeControl* aControl,
                               TTouchContinuousFeedback aFeedback,
                               const TPointerEvent* aPointerEvent,
                               TInt aIntensity,
                               TUint32 aTimeout) = 0;
    virtual void StartFeedback(CCoeControl* aControl,
                               TTouchContinuousFeedback aFeedback,
                               const TPointerEvent* aPointerEvent,
                               const TInt& aIntensity,
                               TTimeIntervalMicroSeconds32& aTimeout) = 0;
    virtual void StopFeedback(CCoeControl* aControl) = 0;
    virtual void ModifyFeedback(CCoeControl* aControl,
                                TInt aIntensity) = 0;
    };

#endif // __AK_TOUCHFEEDBACK_SUBSTITUTE_H__
