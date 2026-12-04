// savenotf.h -- PORT GLUE, not upstream source (this chunk's copy).
//
// BAFL save-notification interface.  This chunk's copy replaces the shared
// uikon/imports one, whose MShutdownEventObserver predates the genuine
// three-argument signature (MSaveObserver::TSaveType, TBool power-off,
// TPowerState) that genuine UIKON/UIKLAF (lafshut.h, EikLafShutStarter.h)
// implement and EIKSRVUI.MMP's sources need.
#ifndef __SAVENOTF_H_STUB__
#define __SAVENOTF_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Shutdown-event observer (UI framework shutdown path). */
class MShutdownEventObserver
	{
public:
	virtual void HandleShutdownEventL(MSaveObserver::TSaveType aSaveType,
	                                  TBool aPowerOff,
	                                  TPowerState aEvent) = 0;
protected:
	virtual ~MShutdownEventObserver() {}
	};

#endif // __SAVENOTF_H_STUB__
