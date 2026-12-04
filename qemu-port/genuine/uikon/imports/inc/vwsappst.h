// vwsappst.h -- PORT GLUE, not upstream source.
//
// VWS view-server application state.  Declarations only; bodies are link stubs.
#ifndef __VWSAPPST_H_STUB__
#define __VWSAPPST_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <vwsdef.h>

/** Application state propagated to the view server. */
class TVwsAppState
	{
public:
	TVwsAppState();
	TVwsAppState(const TVwsViewId& aViewId, TBool aVisible, TBool aForeground);

public:
	TVwsViewId iViewId;
	TBool iVisible;
	TBool iForeground;
	};

#endif // __VWSAPPST_H_STUB__
