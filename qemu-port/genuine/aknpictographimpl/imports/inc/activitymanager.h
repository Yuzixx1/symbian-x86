/* activitymanager.h -- PORT SUBSTITUTE (genuine/aknpictographimpl/imports/inc).

   DECLARATIONS ONLY.  No inline body, no data, no behaviour.

   AknPictographAnimator.cpp includes <activitymanager.h> and uses
   CUserActivityManager.  On a device that header comes from the S60 "Activity
   Manager" library, which is NOT part of this workspace: the only copy of the
   name here is
   upstream-symbian/oss.FCL.sf.os.ossrv/genericservices/s60compatibilityheaders/
   activitymanager/activitymanager.h, and its entire body is
   `#include <bafl/activitymanager.h>` -- a pointer at the Symbian-supplied
   header that ships with the binary library.  No source and, crucially, no
   export: upstream-symbian/.../apputils/eabi/BAFLu.DEF (BAFL's genuine EABI
   def) carries no CUserActivityManager entry at all, so these three calls can
   never bind to a resident genuine image in this workspace.

   The signatures below are exactly those the genuine source exercises:

     iUserActivityManager = CUserActivityManager::NewL( CActive::EPriorityStandard );
     iUserActivityManager->Start( KUserActivityTimeout,
                                  TCallBack( InactiveCallBack, this ),
                                  TCallBack( ActiveCallBack, this ) );
     delete iUserActivityManager;          // KUserActivityTimeout is a TInt

   Nothing else is declared, so nothing else can be called.  The destructor
   stays virtual because the class derives from CBase, whose destructor the
   genuine <e32base.h> declares IMPORT_C virtual -- so `delete' already
   dispatches through the object's vtable and the compiler null-checks it,
   which is what keeps the absent-library case a no-op instead of a fault.

   The calls themselves are real imports of the genuine source; when the library
   is absent they resolve to the zero-returning port stubs generated into
   imports/aknpictographimpl_stubs.S (manifest obj/aknpictographimpl_stubs.json),
   which the build refuses to extend beyond its declared list.  Consequence,
   stated plainly: with the fallback in effect new-ed activity monitoring does
   not exist -- NewL answers NULL, Start is a no-op that never touches its
   (NULL) `this', and the pictograph animator still runs off its genuine
   CPeriodic timer but never learns about user activity.  That is a fail-closed
   "library absent" answer, never invented pictograph data and never a faked
   export.
*/
#ifndef __AKNPICTOGRAPHIMPL_ACTIVITYMANAGER_SUBSTITUTE_H__
#define __AKNPICTOGRAPHIMPL_ACTIVITYMANAGER_SUBSTITUTE_H__

#include <e32base.h>

class CUserActivityManager : public CBase
    {
    public:
        IMPORT_C static CUserActivityManager* NewL(
            CActive::TPriority aPriority = CActive::EPriorityStandard );
        IMPORT_C virtual ~CUserActivityManager();
        IMPORT_C void Start( TInt aTimeout,
                             TCallBack aInactivityCallBack,
                             TCallBack aActivityCallBack );
    };

#endif // __AKNPICTOGRAPHIMPL_ACTIVITYMANAGER_SUBSTITUTE_H__
