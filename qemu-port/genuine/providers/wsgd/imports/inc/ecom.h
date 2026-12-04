// ecom.h -- SUBSTITUTE for the SDK ECOM header (plugin framework).
//
// Belongs to qemu-port/genuine/providers/wsgd/ (WSGRAPHICDRAWER.DLL provider).
// The genuine drawer sources use ECOM to instantiate graphic-drawer plugins:
//
//   nonnga/graphicdrawer/graphicdrawerfactory.cpp:30
//        REComSession::CreateImplementationL(aType, _FOFF(CWsGraphicDrawer,iDtor_ID_Key))
//   nonnga/graphicdrawer/graphicdrawerfactory.cpp:39
//        REComSession::FinalClose()
//   nonnga/graphicdrawer/graphicdrawer.cpp:150 / wsplugin.cpp:59
//        REComSession::DestroyedImplementation(iDtor_ID_Key)
//
// ECOM has no source and no .def in this tree (no ECM.DLL is built), so the
// declarations are the port's own and the implementation below links against
// genuine/providers/wsgd/imports/ecom_shims.cpp, which reports the framework as
// absent instead of pretending a plugin was created.  The upstream files are
// never edited: the header is force-included (-include ecom.h).
#ifndef __WSGD_ECOM_H_STUB__
#define __WSGD_ECOM_H_STUB__

#include <e32std.h>
#include <e32base.h>

/** Resolver parameters for an interface-implementation instantiation. */
class TEComResolverParams
	{
public:
	TEComResolverParams() : iMatchType(0) {}
	void SetDataType(const TDesC8& aDataType) { iDataType.Set(aDataType); }
	TPtrC8 DataType() const { return iDataType; }
	void SetMatchType(TInt aMatchType) { iMatchType=aMatchType; }
	TInt MatchType() const { return iMatchType; }
private:
	TPtrC8 iDataType;
	TInt iMatchType;
	};

/** Handle to the ECOM plugin framework (subset the drawer sources use). */
class REComSession
	{
public:
	/** Instantiate an implementation by its implementation uid. */
	static TAny* CreateImplementationL(TUid aImplementationUid,
									   TInt aKeyOffset,
									   const TAny* aData=NULL);
	/** Instantiate the default implementation of an interface uid. */
	static TAny* CreateImplementationL(TUid aInterfaceUid,
									   TInt aKeyOffset,
									   const TAny* aData,
									   const TEComResolverParams& aParams);
	static void DestroyedImplementation(TUid aInstanceUid);
	static void FinalClose();
	};

#endif // __WSGD_ECOM_H_STUB__
