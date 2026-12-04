// baerrhan.h -- PORT GLUE, not upstream source.
//
// BAFL error handler + extended error record.  The tree ships no bafl and no
// baerrhan.h, but CEikonEnv's error path and CEikAppUi::HandleError use
// SExtendedError, CBaActiveScheduler and CBaErrorHandler.  Declarations only;
// bodies are link stubs (genuine/uikon/build_uikon.py).
#ifndef __BAERRHAN_H_STUB__
#define __BAERRHAN_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Error-handling response requested by a UI handler (EIKON's error path). */
enum TErrorHandlerResponse
	{
	ENoDisplay = 0,
	EAlertDisplay,
	EQueryDisplay,
	ENoDisplayNoReport,
	EInfoDisplay,
	EErrorNotHandled,
	};

/** Extended error information recorded by the active scheduler (BAFL). */
class SExtendedError
	{
public:
	enum TErrorType
		{
		ESystemStandard = 0,
		ESystemCorruptFile,
		ESystemCorruptResource,
		ESystemCorruptSettingFile,
		};

	SExtendedError();

	TUint32 iErrorNumber;
	TInt iInformation;
	TErrorType iErrorType;
	TBuf8<1> iSpare;
	TUid iComponent;
	};

// BAFL leave/error codes used by CONE's error path and view activation.
const TInt KLeaveExit = -2;
const TInt KLeaveWithoutAlert = -3;
const TInt KErrExtended = -5000;
const TInt KErrExtendedWithText = -5001;
// A plain TInt, not a TUid: EIKON's error path switches on it.
const TInt KUidBaflErrorHandlerValue = 0x101F8AC6;

class CBaErrorHandler;

/** Active scheduler with BAFL's extended-error support. */
class CBaActiveScheduler : public CActiveScheduler
	{
public:
	IMPORT_C CBaActiveScheduler();
	IMPORT_C static const SExtendedError& ExtendedError();
	IMPORT_C static void ExtendedError(const SExtendedError& aError);
	IMPORT_C static void ResetExtendedError();
	// BAFL scheduler extensions used by EIKON's exit path.
	IMPORT_C static void Exit();
	IMPORT_C static void LeaveNoAlert();
	IMPORT_C static void DisplayExtendedError(const TUid& aComponent, TInt aError);
	IMPORT_C static TInt DisplayExtendedError(TInt aError, TDes& aErrorText,
	                                          TDes& aContextText);
	};

/** BAFL error handler: decides whether an error is reported and to whom. */
class CBaErrorHandler
	{
public:
	IMPORT_C static TErrorHandlerResponse CallBack(TUint32 aError,
	                                               TDes& aErrorText,
	                                               TDes& aContextText);
	};

#endif // __BAERRHAN_H_STUB__
