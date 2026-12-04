// apsscan.h -- PORT GLUE, not upstream source.
//
// APPARC application scanner (reports newly installed applications).
#ifndef __APGICNFL_H_DUMMY__
#define __APGICNFL_H_DUMMY__
#endif
#ifndef __APSSCAN_H_STUB__
#define __APSSCAN_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Observer of application-scan events (APPARC). */
class MApaAppScannerObserver
	{
public:
	virtual void HandleScanComplete(TInt aError) = 0;
	};

#endif // __APSSCAN_H_STUB__
