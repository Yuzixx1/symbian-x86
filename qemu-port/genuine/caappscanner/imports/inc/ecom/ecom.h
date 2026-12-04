// ecom.h -- SUBSTITUTE for the SDK ECOM plugin-framework header.
//
// ECOM (and its registry .rsc, which only rcomp could produce) is absent from
// this tree -- audit blocker C/D.  FBSERV includes it only to enumerate
// rasteriser/shaper plugin implementations (FBSTOP.CPP LoadOpenFontLibraries /
// LoadShaperFactories) and to close the session at shutdown.  The substitute
// declares exactly that surface; REComSession's bodies are in
// ../../ecom_stub.cpp and always report "no registry" (KErrNotSupported), so
// FBSERV keeps its built-in software path.
#ifndef __ECOM_ECOM_H_STUB__
#define __ECOM_ECOM_H_STUB__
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
		TInt aDtorKeyOffset, TAny* aParams);
	IMPORT_C static void DestroyedImplementation(TUid aKey);
	};

/** Resolver UID used by FBSERV's ROM-only lookups (SDK value).  The OpenFont
 * interface UIDs are NOT redeclared here: the genuine openfontconstants.h
 * (fontstore/inc) defines them as `const TInt` with the true values, and a
 * second declaration would be a conflicting-definition error. */
const TUid KRomOnlyResolverUid = {0x10009D8D};
#endif
