// Port glue -- NOT upstream source.
//
// Central Repository (CENREP) client API, declaration-only subset used by the
// genuine CONE/UIKON sources.  The tree contains no centralrepository.lib and
// no CENREP server, so these declarations are supplied here and their bodies
// come from the build's link stubs (genuine/uikon/build_uikon.py).  Signature
// shapes follow the published 9.x S60 API; this is not a copy of any header in
// the tree.
#ifndef __CENTRALREPOSITORY_H__
#define __CENTRALREPOSITORY_H__

#include <e32std.h>
#include <e32base.h>

class CRepository : public CBase
	{
public:
	enum TTransactionMode
		{
		EReadWriteTransaction = 1,
		EConcurrentReadWriteTransaction,
		EReadTransaction,
		};

	IMPORT_C static CRepository* NewL(TUid aRepositoryUid);
	IMPORT_C static CRepository* NewLC(TUid aRepositoryUid);
	~CRepository();

	IMPORT_C TInt Get(TUint32 aId, TInt& aValue);
	IMPORT_C TInt Get(TUint32 aId, TDes16& aValue);
	IMPORT_C TInt Get(TUint32 aId, TDes8& aValue, TInt aActualLength = 0);
	IMPORT_C TInt Set(TUint32 aId, TInt aValue);
	IMPORT_C TInt Set(TUint32 aId, const TDesC16& aValue);
	IMPORT_C TInt Set(TUint32 aId, const TDesC8& aValue);
	IMPORT_C TInt Create(TUint32 aId, TInt aValue);
	IMPORT_C TInt Delete(TUint32 aId);
	IMPORT_C TInt Reset();
	IMPORT_C TInt StartTransaction(TTransactionMode aMode);
	IMPORT_C TInt CommitTransaction();
	IMPORT_C TInt CommitTransaction(TUint32& aKeyInfo);
	IMPORT_C TInt CancelTransaction();
	IMPORT_C void CleanupCancelTransactionPushL();
	IMPORT_C TInt NotifyRequest(TUint32 aId, TUint32 aMask, TRequestStatus& aStatus);
	IMPORT_C TInt NotifyCancel(TUint32 aId, TUint32 aMask);
	IMPORT_C TInt NotifyRequestCancel(TRequestStatus& aStatus);
	// Key enumeration: apsiconcaptionoverride.cpp walks the icon-caption
	// repository's per-application sub-keys with these (FindL on a partial key
	// plus the KUidKey|KAppBits prefix, FindEqL for an exact match).
	IMPORT_C TInt FindL(TUint32 aPartialKey, TUint32 aMask, RArray<TUint32>& aKeyList);
	IMPORT_C TInt FindEqL(TUint32 aPartialKey, TUint32 aMask, RArray<TUint32>& aKeyList);
	IMPORT_C TInt Get(TUint32 aId, TDes16& aValue, TInt aActualLength);

private:
	// Opaque: the real implementation is a CENREP client session that this
	// port does not have.  Layout is port-local.
	TInt iReserved[8];
	};

#endif // __CENTRALREPOSITORY_H__
