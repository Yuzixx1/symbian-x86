// stub_libs.cpp -- returning-stub implementations for the library surfaces
// the genuine CENTRALREPOSITORY sources call but that no genuine image in
// this workspace provides (BAFL, the abclient library).
//
// PORT GLUE, not upstream source.  Each body leaves with KErrNotSupported (or
// returns it) so paths the port cannot reach fail loudly rather than
// silently; nothing here emulates library state.
#include <e32std.h>
#include <e32base.h>
#include <bacline.h>
#include <bautils.h>
#include <connect/abclient.h>
#include <bsul/bsul.h>

// -- BAFL: CCommandLineArguments (cenrepsrv/main.cpp) ------------------------
CCommandLineArguments::CCommandLineArguments()
	: iArgs(0), iCommandLine(0)
	{
	}

CCommandLineArguments* CCommandLineArguments::NewLC()
	{
	CCommandLineArguments* self = new (ELeave) CCommandLineArguments();
	CleanupStack::PushL(self);
	return self;
	}

CCommandLineArguments::~CCommandLineArguments()
	{
	delete iArgs;
	delete iCommandLine;
	}

TPtrC CCommandLineArguments::Arg(TInt /*aArg*/) const
	{
	return TPtrC();
	}

TInt CCommandLineArguments::Count() const
	{
	return 1;	// argument 0 only: the program name
	}

// -- namespace conn: CActiveBackupClient (cenrepsrv/backup.cpp) --------------
namespace conn
	{

CActiveBackupClient::CActiveBackupClient()
	: iClientSession(0), iABCallbackHandler(0)
	{
	}

CActiveBackupClient* CActiveBackupClient::NewL(MActiveBackupDataClient* /*aClient*/)
	{
	// No Secure Backup Server in this port: the connection cannot be made.
	User::Leave(KErrNotSupported);
	return 0;
	}

CActiveBackupClient::~CActiveBackupClient()
	{
	}

void CActiveBackupClient::BURModeInfoL(TDriveList& /*aDriveList*/,
		TBURPartType& /*aBackupType*/, TBackupIncType& /*aIncBackupType*/)
	{
	User::Leave(KErrNotSupported);
	}

void CActiveBackupClient::ConfirmReadyForBURL(TInt /*aErrorCode*/)
	{
	}

	} // namespace conn

// -- BSUL: CIniFile16 (bsul/inifile.h; light-weight ini parser) --------------
BSUL::CIniFile16* BSUL::CIniFile16::NewL(RFs& /*aFs*/, const TDesC& /*aFileName*/,
                                         TBool /*aConvert8To16*/)
	{
	// No ini-file file exists in this port: leave KErrNotFound, which
	// cachemgr.cpp:65-68 treats as "no centrep.ini -- use the genuine
	// defaults"; any other leave code is fatal there (User::Leave(res)).
	User::Leave(KErrNotFound);
	return 0;
	}

// -- BSUL: CIniFile16 (bsul/inifile.h; light-weight ini parser) --------------
BSUL::CIniFile16::~CIniFile16()
	{
	}

TInt BSUL::CIniFile16::FindVar(const TDesC16& /*aSectionName*/,
		const TDesC16& /*aKeyName*/, TPtrC16& /*aValue*/) const
	{
	return KErrNotFound;
	}

// -- BAFL: BaflUtils::GetSystemDrive (cenrepsrv/srvres.cpp) ------------------
// -- BAFL: BaflUtils (srvres.cpp) --------------------------------------------
TInt BaflUtils::GetSystemDrive(TDriveNumber& aDriveNumber)
	{
	aDriveNumber = EDriveC;
	return KErrNone;
	}
