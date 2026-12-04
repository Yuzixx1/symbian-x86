// viewclipartner.h -- PORT GLUE, not upstream source.
//
// VWS view-server client wrapper.  The view server (and its client library) is
// not in this tree, but the genuine CONE sources own a CVwsSessionWrapper and
// forward view activation to it.  Declarations only: every method is a link
// stub, so view activation answers KErrNotSupported (there is no view server
// yet -- FBSERV/WSERV/VWS are later stages of the desktop programme).
#ifndef __VIEWCLIPARTNER_H_STUB__
#define __VIEWCLIPARTNER_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <w32std.h>
#include <vwsdef.h>

/** Receives view events from the view server. */
class MVwsSessionWrapperObserver
	{
public:
	virtual void HandleViewEventL(const TVwsViewEvent& aEvent) = 0;
	};

/** Client session to the VWS view server. */
class CVwsSessionWrapper : public CBase
	{
public:
	IMPORT_C static CVwsSessionWrapper* NewL(MVwsSessionWrapperObserver& aObserver);
	IMPORT_C static CVwsSessionWrapper* NewLC(MVwsSessionWrapperObserver& aObserver);
	~CVwsSessionWrapper();

	IMPORT_C TInt ActivateView(const TVwsViewId& aViewId, const TUid& aCustomMessageId,
	                           const TDesC8& aCustomMessage, TBool aActivatingTopView);
	IMPORT_C void ActivateViewViaViewEvent(const TVwsViewIdAndMessage& aEvent);
	IMPORT_C TInt CreateActivateViewEvent(const TVwsViewId& aViewId,
	                                      const TUid& aCustomMessageId,
	                                      const TDesC8& aCustomMessage,
	                                      TBool aActivatingTopView);
	IMPORT_C TInt DeactivateActiveView();
	IMPORT_C TInt DeactivateActiveViewIfOwnerMatch();
	IMPORT_C TInt GetCurrentActiveViewInSystem(TVwsViewId& aViewId);
	IMPORT_C TInt AddView(const TVwsViewId& aViewId);
	IMPORT_C TInt RemoveView(const TVwsViewId& aViewId);
	IMPORT_C TInt NotifyNextDeactivation(const TVwsViewId& aViewId);
	IMPORT_C TInt NotifyNextDeactivation();
	IMPORT_C TInt NotifyNextActivation(const TVwsViewId& aViewId);
	IMPORT_C TInt NotifyNextActivation();
	IMPORT_C TInt RequestCustomMessage(TDes8& aCustomMessage);
	IMPORT_C TInt CheckSourceOfViewSwitch(TBool& aResult,
	                                      const TSecurityPolicy& aSecurityPolicy,
	                                      const char* aDiagnostic);
	IMPORT_C TInt SetSystemDefaultView(const TVwsViewId& aViewId);
	IMPORT_C TInt SetSystemDefaultView(const TVwsViewId& aViewId, TInt aMode);
	IMPORT_C TInt GetSystemDefaultView(TVwsViewId& aViewId);
	IMPORT_C TInt EnableExternalViewSwitches(TBool aEnable);
	IMPORT_C void SetWindowBackgroundColor(TRgb aColor);

private:
	MVwsSessionWrapperObserver& iObserver;
	};

#endif // __VIEWCLIPARTNER_H_STUB__
