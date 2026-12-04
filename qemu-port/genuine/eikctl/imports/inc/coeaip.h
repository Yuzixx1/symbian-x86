// coeaip.h -- PORT SUBSTITUTE (genuine/eikctl/imports/inc), not upstream source.
//
// Cone's MCoeFepAwareTextEditor family.  The genuine COEINPUT.H in this tree
// carries only forward declarations, so this supplies the API surface the
// genuine EIKCTL/EIKCOCTL editors implement/override (same shape as the avkon
// chunk's copy).  Unlike that copy, the hooks are virtual with default bodies
// rather than pure virtual: the genuine source files implement a slightly
// different SDK revision of these signatures, and making them abstract would
// reject `new CEikSecretEditor` / `new CEikMfneExtension`.
#ifndef __AK_EIKCTL_COEAIP_SUBSTITUTE_H__
#define __AK_EIKCTL_COEAIP_SUBSTITUTE_H__

#include <e32base.h>
#include <w32std.h>
#include <txtfrmat.h>
#include <frmtlay.h>
#include <txtetext.h>

class CFepInlineText;

class MFepPointerEventHandlerDuringInlineEdit
    {
public:
    virtual void HandlePointerEventDuringInlineEditL(
        TPointerEvent::TType /*aType*/, TUint /*aModifiers*/,
        TInt /*aPositionInInlineEdit*/) {}
    virtual TBool HandlePointerEventInInlineTextL(
        TPointerEvent::TType /*aType*/, TUint /*aModifiers*/,
        TInt /*aPositionInInlineEdit*/) { return EFalse; }
protected:
    virtual ~MFepPointerEventHandlerDuringInlineEdit() {}
    };

class MCoeFepAwareTextEditor_Extension1
    {
public:
    class CState : public CBase
        {
        public:
            virtual TUid TypeUid() const { return TUid::Null(); }
            virtual TInt Reserved_1() { return 0; }
            virtual ~CState() {}
        protected:
            CState() {}
        };
    virtual void StartOrStopObservingInputContextL(CFepInlineText*) {}
    virtual TBool IsObservingInputContext() const { return EFalse; }
    virtual MCoeFepAwareTextEditor_Extension1::CState* CreateFepStateL() const
        { return NULL; }
    virtual void SetCursorSpeed(TInt) {}
    virtual TInt GetCursorSpeed() const { return 0; }
    virtual void MCoeFepAwareTextEditor_Extension1_Reserved_2() {}
    virtual void MCoeFepAwareTextEditor_Extension1_Reserved_3() {}
    virtual void MCoeFepAwareTextEditor_Extension1_Reserved_4() {}
protected:
    virtual ~MCoeFepAwareTextEditor_Extension1() {}
    };

class MCoeFepAwareTextEditor
    {
public:
    virtual void StartFepInlineEditL(TBool, TInt, const MDesC16Array*, TInt,
                                     MFepPointerEventHandlerDuringInlineEdit&) {}
    virtual void UpdateFepInlineTextL(const TDesC&, TInt) {}
    virtual void SetInlineEditingCursorVisibilityL(TBool) {}
    virtual void CancelFepInlineEdit() {}
    virtual TInt DocumentLengthForFep() const { return 0; }
    virtual TInt DocumentMaximumLengthForFep() const { return 0; }
    virtual void GetFepTextSelection(TCharFormat&, TCharFormat&,
                                     TCursorSelection&) const {}
    virtual void SetFepTextSelection(TInt, TInt) {}
    virtual TBool IsKnowledgeOfFep(TBool&) { return EFalse; }
    virtual MCoeFepAwareTextEditor_Extension1* Extension1(TBool&) { return NULL; }
protected:
    virtual ~MCoeFepAwareTextEditor() {}
    };

class MCoeCaptionRetrieverForFep
    {
public:
    virtual void GetCaptionForFep(TDes&) const {}
protected:
    virtual ~MCoeCaptionRetrieverForFep() {}
    };

class MCoeFepObserver;
typedef void (*TCoeFepObserverFunction)(MCoeFepObserver&);
// CEikEdwin registers this observer callback; its declaration lives in the
// SDK's FEP header, which is absent from this workspace.
void FepObserverHandleStartOfTransactionL(MCoeFepObserver& aFepObserver);

// Genuine COEMAIN.H only forward-declares CCoeFep; CEikEdwin calls
// CancelTransaction() through a CCoeFep pointer.
class CCoeFep : public CBase
    {
public:
    virtual void CancelTransaction();
    virtual ~CCoeFep();
    };

#endif // __AK_EIKCTL_COEAIP_SUBSTITUTE_H__
