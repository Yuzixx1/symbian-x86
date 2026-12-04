// cenrep_stub.cpp -- Central Repository client bodies for the genuine APLIST
// build.  PORT GLUE, not Symbian source.
//
// The CENREP (Central Repository) component is not in this tree: no
// centralrepository.h, no cenrep.lib, no CENREP server.  The published client
// API subset that apsiconcaptionoverride.cpp uses is declared in
// genuine/aplist/imports/inc/centralrepository.h and given bodies here.
//
// Every access reports KErrNotFound, which is exactly the "no overrides
// configured" answer: CApaIconCaptionOverrides::LoadFromCenRepL ignores the
// FindL return and TRAP_IGNORE's the CRepository::NewL in its constructor, so
// the icon-caption override layer stays inactive and APLIST falls back to the
// captions in the registration files.  Returning a fabricated success here
// would invent override data that no repository holds.
#include <e32std.h>
#include <e32base.h>
#include <centralrepository.h>

CRepository* CRepository::NewL(TUid)   { User::Leave(KErrNotFound); return 0; }
CRepository* CRepository::NewLC(TUid)  { User::Leave(KErrNotFound); return 0; }
CRepository::~CRepository() {}

TInt CRepository::Get(TUint32,TInt&)               { return KErrNotFound; }
TInt CRepository::Get(TUint32,TDes16&)             { return KErrNotFound; }
TInt CRepository::Get(TUint32,TDes16&,TInt)        { return KErrNotFound; }
TInt CRepository::Get(TUint32,TDes8&,TInt)         { return KErrNotFound; }
TInt CRepository::Set(TUint32,TInt)                { return KErrNotFound; }
TInt CRepository::Set(TUint32,const TDesC16&)      { return KErrNotFound; }
TInt CRepository::Set(TUint32,const TDesC8&)       { return KErrNotFound; }
TInt CRepository::Create(TUint32,TInt)             { return KErrNotFound; }
TInt CRepository::Delete(TUint32)                  { return KErrNotFound; }
TInt CRepository::Reset()                          { return KErrNotFound; }
TInt CRepository::StartTransaction(TTransactionMode)  { return KErrNotFound; }
TInt CRepository::CommitTransaction()              { return KErrNotFound; }
TInt CRepository::CommitTransaction(TUint32&)      { return KErrNotFound; }
TInt CRepository::CancelTransaction()              { return KErrNotFound; }
void CRepository::CleanupCancelTransactionPushL()  { User::Leave(KErrNotFound); }
TInt CRepository::NotifyRequest(TUint32,TUint32,TRequestStatus&) { return KErrNotFound; }
TInt CRepository::NotifyCancel(TUint32,TUint32)    { return KErrNotFound; }
TInt CRepository::NotifyRequestCancel(TRequestStatus&) { return KErrNotFound; }
TInt CRepository::FindL(TUint32,TUint32,RArray<TUint32>& aKeyList)
	{
	aKeyList.Reset();
	return KErrNotFound;
	}
TInt CRepository::FindEqL(TUint32,TUint32,RArray<TUint32>& aKeyList)
	{
	aKeyList.Reset();
	return KErrNotFound;
	}
