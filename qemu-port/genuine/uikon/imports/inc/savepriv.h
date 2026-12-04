// savepriv.h -- PORT GLUE, not upstream source.
//
// Private save-notification defs (BAFL).  Nothing here is exported to apps.
#ifndef __SAVEPRIV_H_STUB__
#define __SAVEPRIV_H_STUB__

#include <e32std.h>
#include <savenotf.h>

class MSaveObserver;

/** Private save-notification entry point (BAFL). */
class CSaveNotifierPrivate : public CBase
	{
public:
	IMPORT_C static CSaveNotifierPrivate* NewL();
	~CSaveNotifierPrivate();
	IMPORT_C void AddObserverL(MSaveObserver& aObserver);

private:
	TInt iReserved[4];
	};

#endif // __SAVEPRIV_H_STUB__
