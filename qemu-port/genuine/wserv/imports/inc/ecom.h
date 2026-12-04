// ecom.h -- SUBSTITUTE declaration header for the SDK ECOM client (plugin
// framework), ABI-faithful to the genuine one.
//
// The genuine window server loads its graphics plugins through ECOM
// (nonnga/SERVER/wspluginmanager.cpp: REComSession::CreateImplementationL +
// TEComResolverParams).  The genuine client implementation is now built in
// this tree from the unmodified plug-in framework sources
// (genuine/ecom/build_ecom.py -> genuine/build/ECOM.DLL, exported by the
// ordinals of upstream Framework/eabi/EComu.def), so the declarations below
// are the genuine signatures of ECom.h's CI4/CI8/DestroyedImplementation trio
// -- the only surface wspluginmanager.cpp uses.  The mangled names they emit
// (_ZN12REComSession21CreateImplementationLE4TUidlPv, the ...lPvRK19TEComResolverParams
// form and _ZN12REComSession23DestroyedImplementationE4TUid) are exactly the
// EComu.def ordinals 14 / 16 / 19, which is what build_wserv.py binds the
// image's ecom import block against.
//
// TEComResolverParams mirrors upstream Framework/inc/EComResolverParams.h
// member-for-member (TPtrC8 iDataType, TBool iGenericMatch): the object is
// passed by reference straight into genuine ECOM.DLL code, so its layout is
// ABI, not port choice.
#ifndef __ECOM_H_STUB__
#define __ECOM_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Resolver parameters for an interface-implementation instantiation
(genuine Framework/inc/EComResolverParams.h layout; see the header comment). */
class TEComResolverParams
	{
public:
	TEComResolverParams() : iGenericMatch(0) {}
	const TDesC8& DataType() const { return iDataType; }
	void SetDataType(const TDesC8& aDataType) { iDataType.Set(aDataType); }
	TBool IsGenericMatch() const { return iGenericMatch; }
	void SetGenericMatch(TBool aGenericMatch) { iGenericMatch = aGenericMatch; }
private:
	TPtrC8 iDataType;
	TBool iGenericMatch;
	};

/** Handle to the ECOM plugin framework (genuine ECom.h CI4/CI8 subset). */
class REComSession
	{
public:
	/** Instantiate an implementation by implementation uid (CI4). */
	static TAny* CreateImplementationL(TUid aImplementationUid,
	                                  TInt32 aKeyOffset,
	                                  TAny* aConstructionParameters = NULL);
	/** Resolve an interface uid with the resolver parameters, then
	instantiate (CI8). */
	static TAny* CreateImplementationL(TUid aInterfaceUid,
	                                  TInt32 aKeyOffset,
	                                  TAny* aConstructionParameters,
	                                  const TEComResolverParams& aResolutionParameters);
	static void DestroyedImplementation(TUid aInstanceUid);
	};

#endif // __ECOM_H_STUB__
