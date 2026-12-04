// apgdoor.h -- PORT GLUE, not upstream source.
//
// APPARC "door": the server-side entry point applications register so that a
// running instance can be reached.  Declarations only.
#ifndef __APGDOOR_H_STUB__
#define __APGDOOR_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <apaid.h>

/** Server-side reachability door (APPARC). */
class TApaAppDoor
	{
public:
	TApaAppDoor();

	TBool IsOpen() const;
	void Close();

private:
	TInt iReserved[4];
	};

#endif // __APGDOOR_H_STUB__
