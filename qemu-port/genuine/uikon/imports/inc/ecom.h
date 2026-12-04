// ecom.h -- PORT GLUE, not upstream source.
//
// ECOM plug-in framework.  ECOM.DLL is a resident genuine image
// (genuine/ecom/build_ecom.py, EComu.def ordinals); UIKON/CONE/EIKCORE use
// this substitute to declare its surface.  [PH23-ABI] The REComSession
// static/member split matches the genuine ECom.h -- see the class below.
#ifndef __ECOM_H_STUB__
#define __ECOM_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** One plug-in implementation's metadata (ECOM). */
class CImplementationInformation : public CBase
	{
public:
	TUid ImplementationUid() const;
	TInt Version() const;
	const TDesC8& DataType() const;
	const TDesC& DisplayName() const;
	const TDesC& OpaqueData() const;
	TBool Disabled() const;
	TInt RomOnly() const;

private:
	TUid iImplementationUid;
	TInt iVersion;
	TInt iReserved[4];
	};

/** Array of plug-in implementations (ECOM). */
typedef RPointerArray<CImplementationInformation> RImplInfoPtrArray;

/** ECOM session: enumerates and instantiates plug-ins (ECOM). */
class REComSession : public RSessionBase
	{
public:
	// [PH23-ABI] The static/member split below now matches the genuine
	// pluginfw/Framework/inc/ECom.h for every method ECOM.DLL exports
	// (EComu.def).  The previous all-static substitute dropped the implicit
	// this from member calls: measured ph23b, CDiscoverNewImplementation::
	// Start's `iEComSession->NotifyOnChange(iStatus)` compiled with NO this,
	// ECOM.DLL's genuine member body read this from the caller's first stack
	// argument (&iStatus = 0x0776c1dc) and iHandle from it (0), and the
	// async exec 37 SessionSend panicked KERN-EXEC 0 EBadHandle.
	IMPORT_C REComSession();
	IMPORT_C static REComSession& OpenL();
	IMPORT_C void Close();
	IMPORT_C static TUid GetImplementationUidL(TUid aInstanceKey);
	IMPORT_C static void DestroyedImplementation(TUid aInstanceKey);
	IMPORT_C static void FinalClose();
	IMPORT_C void NotifyOnChange(TRequestStatus& aStatus);
	IMPORT_C void CancelNotifyOnChange(TRequestStatus& aStatus);
	IMPORT_C static void ListImplementationsL(TUid aInterfaceUid,
	                                          RImplInfoPtrArray& aImplInfoArray);
	IMPORT_C static TAny* CreateImplementationL(TUid aImplementationUid,
	                                            TUid& aInstanceKey);
	IMPORT_C static TAny* CreateImplementationL(TUid aImplementationUid,
	                                            TInt32 aKeyOffset);
	};

/** Standard plug-in entry point record (ECOM). */
class TImplementationProxy
	{
public:
	TInt32 iImplementationUid;
	void* iNewFunc;
	};

#endif // __ECOM_H_STUB__
