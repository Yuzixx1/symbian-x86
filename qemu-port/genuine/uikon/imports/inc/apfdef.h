// apfdef.h -- PORT GLUE, not upstream source.
//
// APPARC file/executable defs: the app-DLL signatures and entry-point names that
// CEikApplication/CEikLibrary look up.  Declarations only.
#ifndef __APFDEF_H_STUB__
#define __APFDEF_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>

class CApaApplication;
class CApaProcess;

/** Monitors a folder for file-system changes (BAFL/APPARC). */
class CApaFsMonitor : public CBase
	{
public:
	enum TNotifyType
		{
		ENotifyNewFile = 0x01,
		ENotifyDelete = 0x02,
		ENotifyRename = 0x04,
		ENotifyAll = 0x07,
		};

	IMPORT_C static CApaFsMonitor* NewL(RFs& aFs, const TDesC& aPath,
	                                    TCallBack aCallBack);
	~CApaFsMonitor();
	IMPORT_C TInt Start(TInt aNotifyType);
	IMPORT_C void Cancel();

private:
	TInt iReserved[4];
	};

/** Application-picture factory handed to MPictureFactory clients (APPARC). */
class TApaPictureFactory
	{
public:
	TApaPictureFactory(CApaProcess* aProcess);

	CApaProcess* Process() const;
	void NewPictureL(TPictureHeader& aHeader, const CStreamStore& aStore) const;

private:
	CApaProcess* iProcess;
	};

/** Entry-point record every app DLL exports (APPARC).
 *
 * The declaration, the member set and the IMPORT_C constructors are
 * appsupport/appfw/apparchitecture/inc/apaapp.h's own: APPARC passes this class
 * BY VALUE (CApaProcess::AddNewDocumentL, EikStart::RunApplication in
 * EIKCOREU.DEF @394), so its size is part of the call ABI -- four words, and the
 * constructors are real APPARC exports (APPARCU.DEF @170/@171/@172/@173/@174/
 * @175/@293/@294), not port-local bodies. A narrower substitute silently
 * mismatches the stack frame of an APPARC/CONE callee.
 */
class CImplementationInformation;

class TApaApplicationFactory
	{
public:
	typedef CApaApplication* (*TFunction)();
public:
	IMPORT_C TApaApplicationFactory();
	IMPORT_C TApaApplicationFactory(TFunction aFunction);
	IMPORT_C TApaApplicationFactory(const CImplementationInformation& aEmbeddedApplicationInformation);
	IMPORT_C TApaApplicationFactory(TUid aEmbeddedApplicationUid);
	CApaApplication* CreateApplicationL() const;
	HBufC* AppFileNameL() const;
	TUid AppFileUid() const;
private:
	enum TType
		{
		ETypeFunction,
		ETypeEmbeddedApplicationInformation,
		ETypeEmbeddedApplicationUid
		};
private:
	TType iType;
	TUint iData;
	mutable CApaApplication* iApplication;
	TInt iSpare2;
	};

#endif // __APFDEF_H_STUB__
