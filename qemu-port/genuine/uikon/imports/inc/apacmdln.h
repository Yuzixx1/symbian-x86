// apacmdln.h -- PORT GLUE, not upstream source.
//
// APPARC command line: the launch command, document name and tail.  CEikProcess
// and CEikLibrary read it during start-up.  Declarations only; bodies are link
// stubs, so a launch command line carries no document name until APPARC runs.
#ifndef __APACMDLN_H_STUB__
#define __APACMDLN_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>
#include <apadef.h>

class CApaCommandLine : public CBase
	{
public:
	IMPORT_C static CApaCommandLine* NewL();
	IMPORT_C static CApaCommandLine* NewLC();
	IMPORT_C static CApaCommandLine* NewL(const TDesC8& aBuffer);
	IMPORT_C static CApaCommandLine* NewLC(const TDesC8& aBuffer);
	~CApaCommandLine();

	IMPORT_C void SetCommandL(TInt aCommand);
	IMPORT_C void SetCommandL(TApaCommand aCommand);
	IMPORT_C void SetDocumentNameL(const TDesC& aDocumentName);
	IMPORT_C void SetTailEndL(const TDesC8& aTailEnd);
	IMPORT_C void SetProcessNameL(const TDesC& aProcessName);
	IMPORT_C void SetOpaqueDataL(const TDesC8& aOpaqueData);
	IMPORT_C void SetFileNamesL(const TDesC& aFileNames);
	IMPORT_C void SetExecutableNameL(const TDesC& aExecutableName);
	IMPORT_C void SetServerUidL(TUid aServerUid);
	IMPORT_C void SetServerRequiredL(TUint aServerDifferentiator);
	IMPORT_C void SetParentWindowGroupID(TInt aWgId);
	IMPORT_C void SetParentWindowGroupId(TInt aWgId);

	IMPORT_C RFs& FsSession() const;
	IMPORT_C void SetFsSessionL(RFs& aFs);
	IMPORT_C void ClearFsSession();
	IMPORT_C TApaCommand Command() const;
	IMPORT_C TPtrC DocumentName() const;
	IMPORT_C TPtrC8 TailEnd() const;
	IMPORT_C void GetDocumentName(TDes& aDocumentName) const;
	IMPORT_C void GetTailEnd(TDes8& aTailEnd) const;
	IMPORT_C void GetProcessName(TDes& aProcessName) const;
	IMPORT_C void GetOpaqueData(TDes8& aOpaqueData) const;
	IMPORT_C void GetFileNames(TDes& aFileNames) const;
	IMPORT_C void GetExecutableName(TDes& aExecutableName) const;
	IMPORT_C TUid ServerUid() const;
	IMPORT_C TBool ServerRequired() const;
	IMPORT_C TInt ParentWindowGroupID() const;
	IMPORT_C TProcessId ParentProcessId() const;
	IMPORT_C TBool IsDefaultScreenSet() const;
	IMPORT_C TInt DefaultScreen() const;
	IMPORT_C void GetFileByHandleL(RFile& aFile) const;
	IMPORT_C TInt AppStartupInstrumentationEventIdBase() const;

	IMPORT_C void SetLibraryNameL(const TDesC& aLibraryName);
	IMPORT_C void GetLibraryName(TDes& aLibraryName) const;
	IMPORT_C static TInt GetCommandLineFromProcessEnvironment(
			CApaCommandLine*& aCommandLine);
	IMPORT_C static void GetCommandLineFromProcessEnvironmentL();
	IMPORT_C void ExternalizeL(RWriteStream& aStream) const;
	IMPORT_C void InternalizeL(RReadStream& aStream);

public: // internal to APPARC
	IMPORT_C static TInt CommandLineLength(const TDesC8& aBuffer);

private:
	TInt iReserved[12];
	};

#endif // __APACMDLN_H_STUB__
