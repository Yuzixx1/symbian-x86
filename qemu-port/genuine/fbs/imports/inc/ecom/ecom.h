// ecom.h -- ABI-faithful declaration header for the GENUINE ECOM client
// (genuine/build/ECOM.DLL, built by genuine/ecom/build_ecom.py, exported by
// the ordinals of upstream pluginfw Framework/eabi/EComu.def).
//
// FBSERV includes it only to enumerate rasteriser/shaper plugin
// implementations (FBSTOP.CPP LoadOpenFontLibraries / LoadShaperFactories),
// to instantiate them (openfontrasterizer.h / OPENFONT.H inlines:
// COpenFontRasterizer::NewL -> REComSession::CreateImplementationL) and to
// close the session at shutdown.  Every declaration below mirrors the
// genuine Framework/inc headers (ECom.h, ImplementationInformation.h,
// EComResolverParams.h + .inl) member-for-member and signature-for-
// signature, because the mangled names must be the exact EComu.def
// ordinals the loader binds (RImplInfoPtrArray is the genuine
// RPointerArray<CImplementationInformation> typedef, NOT a CArrayPtrFlat
// substitute; CreateImplementationL's key offset is TInt32), and because
// the objects are handed by reference straight into genuine ECOM.DLL code
// running in this process.
//
// The retired link stub (ecom_stub.cpp) declared a different, invented
// surface; its declarations left with KErrNotSupported and the layouts
// were never exercised.
#ifndef __ECOM_ECOM_H__
#define __ECOM_ECOM_H__
#include <e32std.h>
#include <e32base.h>
#include <f32file.h>      // TDriveUnit (genuine f32file.h:1654)

/** Implementation description handed out by the resolver.  Member order and
types mirror Framework/inc/ImplementationInformation.h exactly: the objects
are allocated and filled by genuine ECOM.DLL code, and FBSTOP.CPP reads
info->ImplementationUid() through this layout. */
NONSHARABLE_CLASS(CImplementationInformation) : public CBase
	{
public:
	/** This implementation's human readable name (null if none). */
	inline const TDesC& DisplayName() const
		{ return iDisplayName ? *iDisplayName : KNullDesC(); }

	/** The type of data this implementation is registered to handle. */
	inline const TDesC8& DataType() const
		{ return iData ? *iData : KNullDesC8(); }

	/** Opaque data registered for this implementation. */
	inline const TDesC8& OpaqueData() const
		{ return iOpaqueData ? *iOpaqueData : KNullDesC8(); }

	/** The UID identifying this implementation. */
	inline TUid ImplementationUid() const { return iImplementationUid; }

	/** The version of this implementation. */
	inline TInt Version() const { return iVersion; }

	/** The drive this plug-in resides on. */
	inline TDriveUnit Drive() const { return iDrive; }

	/** Whether this implementation may only be loaded from R/O media. */
	inline TBool RomOnly() const { return iRomOnly; }

	/** Whether discovered on R/O media or an upgrade of one that was. */
	inline TBool RomBased() const { return iRomBased; }

	/** The Vendor ID of the plug-in this implementation belongs to. */
	inline TVendorId VendorId() const { return iVid; }

	/** Whether this implementation is disabled. */
	inline TBool Disabled() const { return iDisabled; }

private:
	TUid		iImplementationUid;
	TInt		iVersion;
	HBufC*		iDisplayName;
	HBufC8*		iData;
	HBufC8*		iOpaqueData;
	TBool		iDisabled;
	TDriveUnit	iDrive;
	TBool		iRomOnly;
	TBool		iRomBased;
	TVendorId	iVid;
	TAny*		iExtendedInterfaceList;
	};

/** Pointer array of implementation descriptions.  The genuine typedef
(ImplementationInformation.h:205): RPointerArray<CImplementationInformation>.
ECOM.DLL's client code appends into and FBSERV reads from this array, so the
layout is ABI, not port choice. */
typedef RPointerArray<CImplementationInformation> RImplInfoPtrArray;

/** Resolver parameters (Framework/inc/EComResolverParams.h + .inl layout:
TPtrC8 iDataType; TBool iGenericMatch).  FBSTOP.CPP default-constructs one
and passes it by const reference into genuine ECOM.DLL. */
class TEComResolverParams
	{
public:
	/** Default constructor: an invalid datatype (implies default matching)
	and no generic match. */
	inline TEComResolverParams()
		: iDataType(NULL, 0), iGenericMatch(EFalse) {}

	/** The 'datatype' match pattern (invalid descriptor = default). */
	inline const TDesC8& DataType() const { return iDataType; }

	/** Set the 'datatype' match pattern. */
	inline void SetDataType(const TDesC8& aDataType) { iDataType.Set(aDataType); }

	/** ETrue if generic matching is allowed. */
	inline TBool IsGenericMatch() const { return iGenericMatch; }

	/** Request a generic match. */
	inline void SetGenericMatch(TBool aGenericMatch) { iGenericMatch = aGenericMatch; }

private:
	TPtrC8	iDataType;
	TBool	iGenericMatch;
	};

/** The ECOM session (genuine ECom.h client surface FBSERV uses).  The
signatures are the genuine ones so the mangled names are the exact
EComu.def ordinals: ListImplementationsL(TUid,RImplInfoPtrArray&) = ord 4,
ListImplementationsL(TUid,TEComResolverParams,TUid,RImplInfoPtrArray&) =
ord 6, CreateImplementationL(TUid,TInt32) = ord 13,
DestroyedImplementation(TUid) = ord 19, FinalClose() = ord 1. */
class REComSession
	{
public:
	/** List the implementations of an interface (default resolver). */
	IMPORT_C static void ListImplementationsL(TUid aInterfaceUid,
		RImplInfoPtrArray& aImplInfoArray);

	/** List the implementations of an interface, resolved by the named
	resolver with the given resolution parameters. */
	IMPORT_C static void ListImplementationsL(TUid aInterfaceUid,
		const TEComResolverParams& aResolutionParameters,
		TUid aResolverUid,
		RImplInfoPtrArray& aImplInfoArray);

	/** Instantiate an interface implementation by implementation UID. */
	IMPORT_C static TAny* CreateImplementationL(TUid aImplementationUid,
		TInt32 aDtorKeyOffset);

	/** Destroy an implementation instance (aDtor_ID_Key key offset form). */
	IMPORT_C static void DestroyedImplementation(TUid aInstanceKey);

	/** Release the session when the last client is done. */
	IMPORT_C static void FinalClose();
	};

/** Resolver UID used by FBSERV's ROM-only shaper lookups.  The genuine
value (Framework/inc/ECom.h): the substitute used to declare 0x10009D8D,
which is wrong. */
const TUid KRomOnlyResolverUid = {0x10009D92};
#endif
