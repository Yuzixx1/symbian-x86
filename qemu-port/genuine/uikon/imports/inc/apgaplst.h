// apgaplst.h -- PORT GLUE, not upstream source.
//
// APPARC application list: CEikEmbeddableAppList derives from it to provide the
// embeddable-application list.  Declarations only; bodies are link stubs.
#ifndef __APGAPLST_H_STUB__
#define __APGAPLST_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <apgcli.h>
#include <badesca.h>

/** Observer of app-list changes (APPARC). */
class MApaAppListObserver
	{
public:
	virtual void HandleAppListEvent(TInt aEvent) = 0;
	};

/** Base application list (APPARC). */
class CApaAppList : public CBase
	{
public:
	~CApaAppList();

	IMPORT_C TInt AddObserverL(MApaAppListObserver& aObserver);
	IMPORT_C void RemoveObserver(MApaAppListObserver& aObserver);
	IMPORT_C TInt Init();

protected:
	CApaAppList();

private:
	TInt iReserved[8];
	};

#endif // __APGAPLST_H_STUB__
