// apgwgnam.h -- PORT GLUE, not upstream source.
//
// APPARC window-group naming convention: applications and system servers encode
// their identity in the window group name.  CEikDocument/CEikonEnv read it.
// Declarations only; bodies are link stubs.
#ifndef __APGWGNAM_H_STUB__
#define __APGWGNAM_H_STUB__

#include <e32std.h>
#include <e32base.h>

class RWindowGroup;

class CApaWindowGroupName : public CBase
	{
public:
	IMPORT_C static CApaWindowGroupName* NewL(const TDesC& aCaption,
	                                          TUid aAppUid, TInt aWgId);
	IMPORT_C static CApaWindowGroupName* NewLC(const TDesC& aCaption,
	                                           TUid aAppUid, TInt aWgId);
	IMPORT_C static CApaWindowGroupName* NewL(const RWsSession& aWsSession);
	IMPORT_C static CApaWindowGroupName* NewLC(const RWsSession& aWsSession);
	~CApaWindowGroupName();

	IMPORT_C void SetCaptionL(const TDesC& aCaption);
	IMPORT_C void SetAppUid(TUid aAppUid);
	IMPORT_C void SetWgId(TInt aWgId);
	IMPORT_C void SetDocNameL(const TDesC& aDocName);
	IMPORT_C void SetSystemApp(TBool aSystemApp);
	IMPORT_C void SetHidden(TBool aHidden);
	IMPORT_C void SetBusy(TBool aBusy);
	IMPORT_C void SetRespondsToShutdownEvent(TBool aResponds);
	IMPORT_C void SetWindowGroupName(RWindowGroup& aWindowGroup) const;
	IMPORT_C void SetDocNameIsAFile(TBool aIsAFile);

	IMPORT_C TUid AppUid() const;
	IMPORT_C TInt WgId() const;
	IMPORT_C TBool IsSystemApp() const;
	IMPORT_C TBool IsSystem() const;
	IMPORT_C void SetSystem(TBool aIsSystem);
	IMPORT_C void SetAppReady(TBool aAppReady);
	IMPORT_C TBool DocNameIsAFile() const;
	IMPORT_C TBool RespondsToSwitchFilesEvent() const;
	IMPORT_C void SetRespondsToSwitchFilesEvent(TBool aResponds);
	IMPORT_C TBool IsHidden() const;
	IMPORT_C TBool IsBusy() const;
	IMPORT_C TBool RespondsToShutdownEvent() const;
	IMPORT_C TPtrC Caption() const;
	IMPORT_C TPtrC DocName() const;
	IMPORT_C TBool IsServer() const;
	IMPORT_C TBool IsDocNameValid() const;
	IMPORT_C void SetCaptionL(RWindowGroup& aWindowGroup, const TDesC& aCaption);

private:
	TInt iReserved[16];
	};

#endif // __APGWGNAM_H_STUB__
