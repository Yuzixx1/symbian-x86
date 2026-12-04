// vwsdef.h -- PORT GLUE, not upstream source.
//
// VWS (view server) view identifiers.  The close-to-hardware WSERV client
// headers ARE in the tree (oss.FCL.sf.os.graphics/windowing/windowserver/inc/
// W32STD.H), but the VWS view-management defs are not, and genuine CONE/UIKON
// (MCoeView, CCoeViewManager, CEikAppUi) use them.  Declarations only; the few
// inline bodies are trivial value semantics, everything else is a link stub.
#ifndef __VWSDEF_H_STUB__
#define __VWSDEF_H_STUB__

#include <e32std.h>
#include <w32std.h>

/** Identifies a view: the owning application uid plus the view uid. */
class TVwsViewId
	{
public:
	TVwsViewId();
	TVwsViewId(TUid aAppUid, TUid aViewUid);

	TUid AppUid() const;
	TUid ViewUid() const;
	TBool operator==(const TVwsViewId& aViewId) const;
	TBool operator!=(const TVwsViewId& aViewId) const;
	TVwsViewId& operator=(const TVwsViewId& aViewId);
	static TVwsViewId Null();

public:
	// Public in the reference SDK: CCoeViewManager and the view classes read
	// them directly (aViewId.iAppUid.iUid).
	TUid iAppUid;
	TUid iViewUid;
	};

/** A view id plus the custom activation message travelling with it. */
class TVwsViewIdAndMessage
	{
public:
	TVwsViewIdAndMessage();
	TVwsViewIdAndMessage(const TVwsViewId& aViewId);
	TVwsViewIdAndMessage(const TVwsViewId& aViewId, TUid aCustomMessageId,
	                     const TDesC8& aCustomMessage);

public:
	TVwsViewId iViewId;
	TUid iCustomMessageId;
	TBuf8<8> iCustomMessage;
	};

/** Event types delivered by the VWS view server. */
class TVwsViewEvent
	{
public:
	enum TVwsViewEventType
		{
		EVwsActivateView = 0,
		EVwsActivateViewDifferentInstance,
		EVwsDeactivateView,
		EVwsDeactivateViewDifferentInstance,
		EVwsViewDeactivated,
		EVwsActivationNotification,
		EVwsDeactivationNotification,
		EVwsScreenDeviceChanged,
		};

	TVwsViewEvent();
	TVwsViewEvent(const TVwsViewId& aViewOneId, const TVwsViewId& aViewTwoId,
	              TUid aCustomMessageId, TInt aCustomMessageLength,
	              TVwsViewEventType aType);

public:
	TVwsViewId iViewOneId;
	TVwsViewId iViewTwoId;
	TUid iCustomMessageId;
	TInt iCustomMessageLength;
	TVwsViewEventType iEventType;
	};

/** The null view id (no view). */
const TVwsViewId KNullViewId;

/** View-server error codes (VWS). */
const TInt KErrViewWrongMode = -9100;

#endif // __VWSDEF_H_STUB__
