// coeaip.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The full
// MCoeFepAwareTextEditor family (Cone's FEP interfaces) is not exported by
// this workspace's cone snapshot -- its COEINPUT.H carries only the forward
// declarations, COEFEP.H only CCoeFepLoader.  The definitions below give the
// API surface AvKon sources implement/override, with inline default bodies
// where the reference base classes (compiled into CONE/EIKCORE) supply the
// real behaviour; the port-local base-class layout is the same
// substitute-base-class trade-off genuine/uikon/imports documented for
// VWS/APPARC.
#ifndef __AK_COEAIP_SUBSTITUTE_H__
#define __AK_COEAIP_SUBSTITUTE_H__

#include <e32base.h>
#include <w32std.h>
#include <txtfrmat.h>       // TCharFormat
#include <frmtlay.h>        // format layers
#include <txtetext.h>       // TCursorSelection

class MFepPointerEventHandlerDuringInlineEdit
    {
public:
    virtual void HandlePointerEventDuringInlineEditL(
        TPointerEvent::TType aType,
        TUint aModifiers,
        TInt aPositionInInlineEdit)
        { (void)aType; (void)aModifiers; (void)aPositionInInlineEdit; }
protected:
    ~MFepPointerEventHandlerDuringInlineEdit() {}
    };

class MCoeFepAwareTextEditor_Extension1
    {
public:
    class CState : public CBase
        {
        friend class MCoeFepAwareTextEditor_Extension1;
        public:
            virtual TUid TypeUid() const { return TUid::Null(); }
            virtual TInt Reserved_1() { return 0; }
            virtual ~CState() {}
        protected:
            CState() {}
        };
    virtual void StartOrStopObservingInputContextL(class CFepInlineText* aInlineText)
        { (void)aInlineText; }
    virtual TBool IsObservingInputContext() const { return EFalse; }
    virtual MCoeFepAwareTextEditor_Extension1::CState* CreateFepStateL() const
        { return NULL; }
    virtual void SetCursorSpeed(TInt aSpeed) { (void)aSpeed; }
    virtual TInt GetCursorSpeed() const { return 0; }
    virtual void MCoeFepAwareTextEditor_Extension1_Reserved_2() {}
    virtual void MCoeFepAwareTextEditor_Extension1_Reserved_3() {}
    virtual void MCoeFepAwareTextEditor_Extension1_Reserved_4() {}
    virtual ~MCoeFepAwareTextEditor_Extension1() {}
    };

class MCoeFepAwareTextEditor
    {
public:
    virtual void StartFepInlineEditL(TBool aHasItalicFocus,
        TInt aCursorPositionInDocument,
        const MDesC16Array* aInlineText,
        TInt aPositionOfInsertionPointInInlineText,
        MFepPointerEventHandlerDuringInlineEdit& aPointerEventHandler)
        { (void)aHasItalicFocus; (void)aCursorPositionInDocument;
          (void)aInlineText; (void)aPositionOfInsertionPointInInlineText;
          (void)aPointerEventHandler; }
    virtual void UpdateFepInlineTextL(const TDesC& aNewInlineText,
        TInt aPositionOfInsertionPointInInlineEdit)
        { (void)aNewInlineText; (void)aPositionOfInsertionPointInInlineEdit; }
    virtual void SetInlineEditingCursorVisibilityL(TBool aSetToTrue)
        { (void)aSetToTrue; }
    virtual void CancelFepInlineEdit() {}
    virtual TInt DocumentLengthForFep() const { return 0; }
    virtual TInt DocumentMaximumLengthForFep() const { return 0; }
    virtual void GetFepTextSelection(TCharFormat& aAttributeMask,
        TCharFormat& aAttributeValues, TCursorSelection& aSelection) const
        { (void)aAttributeMask; (void)aAttributeValues; (void)aSelection; }
    virtual void SetFepTextSelection(TInt aCursorPosition,
        TInt aAnchorPosition)
        { (void)aCursorPosition; (void)aAnchorPosition; }
    virtual TBool IsKnowledgeOfFep(TBool& aSetToTrue)
        { aSetToTrue = EFalse; return EFalse; }
    virtual MCoeFepAwareTextEditor_Extension1* Extension1(TBool& aSetToTrue)
        { aSetToTrue = EFalse; return NULL; }
    virtual ~MCoeFepAwareTextEditor() {}
    };

class MCoeCaptionRetrieverForFep
    {
public:
    virtual void GetCaptionForFep(TDes& aCaption) const
        { aCaption = KNullDesC; }
protected:
    ~MCoeCaptionRetrieverForFep() {}
    };

// CCoeFep: this workspace's cone COEFEP.H only defines CCoeFepLoader; the
// base class the AvKon sources drive (HandleChangeInFocus,
// CancelTransaction) is completed here.  Completing after the genuine
// headers' forward declarations is what the prefix-include order gives.
class CCoeFep : public CBase
    {
public:
    IMPORT_C void HandleChangeInFocus();
    IMPORT_C void HandleGainingForeground();
    IMPORT_C void HandleLosingForeground();
    IMPORT_C void CancelTransaction();
    };

#endif // __AK_COEAIP_SUBSTITUTE_H__
