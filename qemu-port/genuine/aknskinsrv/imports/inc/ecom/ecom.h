/* ecom/ecom.h -- this chunk's ECOM header.  The gdi chunk's substitute
   (genuine/gdi/imports/inc/ecom/ecom.h, reused read-only) lacks the
   CreateImplementationL overloads the genuine AknsSrv.cpp uses
   (AknsSrv.cpp:2538/:2549, the TFX ECOM plugins); the genuine reference API
   declares them with a destructor-identifier UID and an instantiation-params
   pointer.  This file is a full replacement (same guard-replaced content plus
   the missing overloads) so the new members can be added inside the class.
   All bodies are port stubs (zero-returning), never skin-server logic. */
#ifndef __AKNSKINSRV_ECOM_H__
#define __AKNSKINSRV_ECOM_H__
#include <e32std.h>
#include <e32base.h>

/** Implementation description handed out by the resolver. */
class CImplementationInformation : public CBase
	{
public:
	TUid ImplementationUid() const { return iUid; }
	TVersion Version() const { return iVersion; }
	const TDesC& DisplayName() const { return iDisplayName; }
	TUid DataType() const { return iDataType; }
public:
	TUid iUid;
	TVersion iVersion;
	TUid iDataType;
	TBuf<64> iDisplayName;
	};

/** Resolver parameters (SDK shape, only ever default-constructed here). */
class TEComResolverParams
	{
public:
	TInt iDataTypeLength;
	TBuf8<64> iDataType;
	};

/** Pointer array of implementation descriptions (default granularity 4). */
class RImplInfoPtrArray : public CArrayPtrFlat<CImplementationInformation>
	{
public:
	RImplInfoPtrArray() : CArrayPtrFlat<CImplementationInformation>(4) {}
	};

/** The ECOM session (registry access). */
class REComSession
	{
public:
	IMPORT_C static void ListImplementationsL(TUid aInterfaceUid,
		RImplInfoPtrArray& aImplInfoArray);
	IMPORT_C static void ListImplementationsL(TUid aInterfaceUid,
		const TEComResolverParams& aResolverParams, TUid aResolverUid,
		RImplInfoPtrArray& aImplInfoArray);
	IMPORT_C static void FinalClose();
	IMPORT_C static TAny* CreateImplementationL(TUid aImplementationUid,
		TInt aDtorKeyOffset);
	IMPORT_C static TAny* CreateImplementationL(TUid aImplementationUid,
		TUid& aDtorUIDKey, TAny* aParams);
	IMPORT_C static void DestroyedImplementation(TUid aKey);
	};

/** Resolver UID used by FBSERV's ROM-only lookups (SDK value).  The OpenFont
 * interface UIDs are NOT redeclared here: the genuine openfontconstants.h
 * (fontstore/inc) defines them as `const TInt` with the true values, and a
 * second declaration would be a conflicting-definition error. */
const TUid KRomOnlyResolverUid = {0x10009D8D};
#endif
