// apgcli.h -- PORT GLUE, not upstream source.
//
// APPARC launcher/recogniser session (RApaLsSession).  CEikProcess, CEikLibrary
// and the task list use it to enumerate and start applications.  Declarations
// only; every call is a link stub answering KErrNotSupported, so the app list is
// empty until APPARC is ported.
#ifndef __APGCLI_H_STUB__
#define __APGCLI_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>
#include <apadef.h>
#include <apaid.h>

class CApaMaskedBitmap;
class CApaWindowGroupName;

/** Application information (APPARC). */
class TApaAppInfo
	{
public:
	TApaAppInfo();
	void SetAppInfo(const TDesC& aFullName, TUid aAppUid, const TDesC& aCaption);

public:
	TFileName iFullName;
	TUid iUid;
	TBuf<256> iCaption;
	};

/** Application caption (APPARC). */
typedef TBuf<256> TApaAppCaption;

/** Application icons (APPARC). */
class TApaAppIcon
	{
public:
	TApaAppIcon();

public:
	CApaMaskedBitmap* iSmallBitmap;
	CApaMaskedBitmap* iLargeBitmap;
	};

/** Landmarks of the launcher: not used by UIKON, needed by apparc headers. */
enum TApaAppListType
	{
	EApaAppListUser = 0,
	};

/** Launcher/recogniser server session (APPARC). */
class RApaLsSession : public RSessionBase
	{
public:
	enum TAppListStatus
		{
		EAppListInvalid = 0,
		EAppListValid,
		EAppListChanged,
		ENoMoreAppsInList,
		};
	IMPORT_C RApaLsSession();
	IMPORT_C TInt Connect();
	IMPORT_C void Close();

	IMPORT_C TInt GetAppInfo(TApaAppInfo& aInfo, TUid aAppUid) const;
	IMPORT_C TInt GetNextAppInfo(TApaAppInfo& aInfo) const;
	IMPORT_C TInt GetNextApp(TApaAppInfo& aInfo) const;
	IMPORT_C TInt StartApp(const CApaCommandLine& aCommandLine);
	IMPORT_C TInt StartApp(CApaCommandLine& aCommandLine, TThreadId& aThreadId,
	                       TRequestStatus* aStatus);
	IMPORT_C TInt StartDocument(const TDesC& aFileName);
	IMPORT_C TInt GetAppIcon(TUid aAppUid, TInt aSizeInPixels,
	                         CApaMaskedBitmap& aAppBitmap);
	IMPORT_C TInt GetAppIcon(TUid aAppUid, TInt aSizeInPixels,
	                         TDes8& aBitmapData);
	IMPORT_C TInt GetAppCapability(TDes8& aCapabilityPackage, TUid aAppUid) const;
	IMPORT_C TInt GetFilteredApps(const TApaEmbeddabilityFilter& aFilter) const;
	IMPORT_C TInt GetNextFilteredApp(TApaAppInfo& aInfo) const;
	IMPORT_C TInt GetAppOwnedFiles(CDir& aDir, TUid aAppUid) const;
	IMPORT_C TInt NumberOfOwnedFiles(TUid aAppUid, TInt& aNumFiles) const;
	IMPORT_C TInt GetDefaultScreenNumber(TInt& aScreenNumber) const;
	IMPORT_C TInt GetDefaultScreenNumber(TInt& aScreenNumber,
	                                     const TUid& aAppUid) const;
	IMPORT_C TInt InsertDataRecognizer(const TUid& aRecognizerUid);
	IMPORT_C TInt RecognizeData(const TDesC& aFileName);
	IMPORT_C TInt RecognizeData(const TDesC8& aBuffer, TUid& aAppUid);
	IMPORT_C TInt GetAcceptedConfidence(TInt& aConfidence) const;
	IMPORT_C TInt SetAcceptedConfidence(TInt aConfidence);
	IMPORT_C TInt IsProgram(const TDesC& aFileName, TBool& aResult) const;
	IMPORT_C TInt GetAppTime(TTime& aTime) const;
	IMPORT_C TInt GetAppCount(TInt& aCount) const;
	IMPORT_C void SetNotify(TRequestStatus& aStatus);
	IMPORT_C TInt NotifyDllChange(TRequestStatus& aStatus);
	IMPORT_C TInt SetLocaleSpecificFileName(TFileName& aFileName) const;
	IMPORT_C TInt ApplicationLanguage(TLanguage& aLanguage) const;
	IMPORT_C TInt ApplicationLanguage(const TUid& aAppUid,
	                                  TLanguage& aLanguage) const;
	IMPORT_C static void SetFsSessionL(RFs& aFs);
	IMPORT_C static void ClearFsSession();

private:
	TInt iReserved[8];
	};

#endif // __APGCLI_H_STUB__
