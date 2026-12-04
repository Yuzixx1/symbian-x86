// touchfeedback.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc), not upstream
// source.  The TouchFeedback component is not in this workspace's package set;
// this declares exactly the API surface the genuine AvKon sources use, with
// port-local behaviour supplied by the link stubs (zero/no-op) and documented
// in qemu-port/genuine/avkon/README.md.
#ifndef __AK_TOUCHFEEDBACK_SUBSTITUTE_H__
#define __AK_TOUCHFEEDBACK_SUBSTITUTE_H__

#include <e32std.h>
#include <w32std.h>         // TPointerEvent
#include <coecntrl.h>       // CCoeControl

// The logical feedback kinds; callers combine values with | and cast the
// result to TTouchFeedbackType, so the enumerators are bit values.
enum TTouchLogicalFeedback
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
    };

// The bitmask form the reference API hands back through e.g.
// MTouchFeedback::InstantFeedback overloads.
typedef TUint32 TTouchFeedbackType;

enum TTouchEventType
    {
    ETouchEventStylusDown = 0,
    ETouchEventStylusDrag,
    ETouchEventStylusUp,
    ETouchEventDown,
    ETouchEventDrag,
    ETouchEventUp,
    };

// Continuous-feedback kinds (the TTouchContinuous* family).
enum TTouchContinuousFeedback
    {
    ETouchContinuousSmooth = 0x0001,
    ETouchContinuousSlider = 0x0002,
    };



class CFeedbackSpec : public CBase
    {
public:
    IMPORT_C static CFeedbackSpec* New();
    virtual ~CFeedbackSpec();
    virtual void AddFeedback(TTouchEventType aType,
                             TTouchLogicalFeedback aFeedback);
    virtual void AddFeedback(TTouchEventType aType,
                             TTouchLogicalFeedback aFeedback,
                             TTouchLogicalFeedback aExtraFeedback);
    virtual void AddTouchPoint(const TPoint& aPoint);
    virtual void EnableAudioFeedback(TBool aEnable);
    virtual void EnableVibraFeedback(TBool aEnable);
    };

class MTouchFeedback
    {
public:
    IMPORT_C static MTouchFeedback* Instance();
    // Destroys the singleton set by SetInstance. No-op in this port: the
    // adaptation backend is absent, Instance() always returns NULL.
    static void DestroyInstance() {}
    virtual ~MTouchFeedback();
    virtual void InstantFeedback(TTouchFeedbackType aFeedback) = 0;
    virtual void InstantFeedback(CCoeControl* aControl,
                                 TTouchLogicalFeedback aFeedback) = 0;
    virtual void InstantFeedback(CCoeControl* aControl,
                                 TTouchLogicalFeedback aFeedback,
                                 const TPointerEvent& aPointerEvent) = 0;
    virtual void InstantFeedback(CCoeControl* aControl,
                                 TTouchLogicalFeedback aFeedback,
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
                                 TTouchLogicalFeedback aFeedback) = 0;
    virtual void SetFeedbackArea(CCoeControl* aControl,
                                 TInt aAreaIndex,
                                 const TRect& aAreaRect,
                                 TTouchLogicalFeedback aFeedback,
                                 TTouchEventType aEvent) = 0;
    virtual void SetFeedbackArea(CCoeControl* aControl,
                                 TInt aAreaIndex,
                                 const TRect& aAreaRect,
                                 const CFeedbackSpec* aSpec) = 0;
    virtual void RemoveFeedbackArea(CCoeControl* aControl,
                                    TInt aAreaIndex) = 0;
    virtual void ChangeFeedbackArea(CCoeControl* aControl,
                                    TInt aAreaIndex,
                                    const TRect& aAreaRect) = 0;
    virtual void StartFeedback(CCoeControl* aControl,
                               TTouchContinuousFeedback aFeedback,
                               const TPointerEvent* aPointerEvent,
                               TInt aIntensity,
                               TTimeIntervalMicroSeconds32 aTimeout) = 0;
    virtual void StopFeedback(CCoeControl* aControl) = 0;
    virtual void ModifyFeedback(CCoeControl* aControl,
                                TInt aIntensity) = 0;
    };

#endif // __AK_TOUCHFEEDBACK_SUBSTITUTE_H__
