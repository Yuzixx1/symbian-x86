// savenotf.h -- PORT GLUE, not upstream source.
//
// Save-notification / shutdown support (BAFL).  The LAF shutdown manager takes an
// MShutdownEventObserver so the kernel can be told the outcome of a device
// shutdown.  Declarations only; bodies are link stubs.
#ifndef __SAVENOTF_H_STUB__
#define __SAVENOTF_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Receives device-shutdown events from the LAF (BAFL). */
class MShutdownEventObserver
	{
public:
	enum TShutdownResponse
		{
		EShutdownProceed = 0,
		EShutdownCancel,
		};

	virtual void HandleShutdownEvent(TShutdownResponse aResponse) = 0;
	};

/** Save-notification API (BAFL). */
class CBAFLSaveNotifier : public CBase
	{
public:
	IMPORT_C static CBAFLSaveNotifier* NewL();
	~CBAFLSaveNotifier();
	IMPORT_C void NotifySaveL(TInt aSaveType);

private:
	TInt iReserved[4];
	};

#endif // __SAVENOTF_H_STUB__
