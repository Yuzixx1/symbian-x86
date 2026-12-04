// fepbase.h -- PORT GLUE, not upstream source.
//
// FEP (front end processor) base types.  The fepbase library is not in this tree,
// but CEikonEnv's FEP support and the UIKON server's FEP settings proxy are its
// clients.  Declarations only; bodies are link stubs (no FEP is installed).
#ifndef __FEPBASE_H_STUB__
#define __FEPBASE_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <centralrepository.h>

class CCoeEnv;

/** FEP on/off key data (FEPBASE). */
class TFepOnOrOffKeyData
	{
public:
	TFepOnOrOffKeyData();
	TFepOnOrOffKeyData(TUint aCharacterCode, TUint aModifierMask,
	                   TUint aModifierValues);

	TBool IsOn() const;
	void SetOn(TBool aOn);

private:
	TBool iOn;
	};

/** The FEP framework's global settings (FEPBASE). */
class CFepGenericGlobalSettings : public CBase
	{
public:
	IMPORT_C static CFepGenericGlobalSettings* NewL(CRepository& aRepository);
	IMPORT_C static CFepGenericGlobalSettings* NewLC(CRepository& aRepository);
	~CFepGenericGlobalSettings();

	IMPORT_C TInt StoreToRepositoryL(TUid aFepUid, const TDesC8& aSettings);
	IMPORT_C TInt GetFepSettingsL(TUid aFepUid, TDes8& aSettings);
	IMPORT_C TInt RemoveFepSettingsL(TUid aFepUid);
	IMPORT_C static void WriteOnStateAndBroadcastL(CRepository& aRepository, TBool aOn,
	                                              TUint aKeyMask);
	IMPORT_C static void WriteOnOrOffKeyDataAndBroadcastL(
			CRepository& aRepository, const TFepOnOrOffKeyData& aKeyData,
			TUint aKeyMask);

private:
	TInt iReserved[8];
	};

#endif // __FEPBASE_H_STUB__
