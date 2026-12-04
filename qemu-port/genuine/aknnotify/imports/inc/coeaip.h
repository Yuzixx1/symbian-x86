// coeaip.h -- PORT GLUE, not upstream source.
//
// Cone's MCoeFepAwareTextEditor family.  The genuine COEINPUT.H in this tree
// only forward declares these interfaces, while the genuine platform
// EIKSECED.H/Aknnumseced.H in the notifsrc include chain derive from them.
// This supplies declaration-only API surface (same shape as the proven
// genuine/eikctl and genuine/avkon substitutes); no FEP logic is invented.
// Import stubs are confined to this chunk's imports/inc/ and are reported by
// tools/r1_genuine_aknnotify_test.py.
#ifndef __AKNNOTIFY_COEAIP_SUBSTITUTE_H__
#define __AKNNOTIFY_COEAIP_SUBSTITUTE_H__

#include <e32base.h>
#include <w32std.h>
#include <txtfrmat.h>
#include <frmtlay.h>
#include <badesca.h>             // MDesC16Array

class CFepInlineText;
class MFepInlineTextFormatRetriever;

class MFepPointerEventHandlerDuringInlineEdit
    {
public:
    virtual void HandlePointerEventDuringInlineEditL(
        TPointerEvent::TType, TUint, TInt) {}
    virtual TBool HandlePointerEventInInlineTextL(
        TPointerEvent::TType, TUint, TInt) { return EFalse; }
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

#endif  // __AKNNOTIFY_COEAIP_SUBSTITUTE_H__
