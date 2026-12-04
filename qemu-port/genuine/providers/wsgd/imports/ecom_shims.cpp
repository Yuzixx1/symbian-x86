// ecom_shims.cpp -- ECOM plugin framework absent: report, never fabricate.
//
// Belongs to qemu-port/genuine/providers/wsgd/ (WSGRAPHICDRAWER.DLL provider).
// The genuine drawer sources resolve graphic-drawer plugins through ECOM
// (nonnga/graphicdrawer/graphicdrawerfactory.cpp).  ECOM is one of the libraries
// named by wsgraphicdrawer_nonnga.mmp (`LIBRARY euser.lib ecom.lib`) that has
// neither source nor a .def in this tree (docs/GUI_BUILD_PATH_AUDIT.md
// blocker C), so no implementation can be instantiated here.
//
// The entry points still have to exist for the image to link.  They return
// NULL, which is exactly the contract the caller checks: CreateLC follows its
// call with User::LeaveIfNull(drawer), so a drawer request becomes a genuine
// KErrNotFound leave at the factory boundary and nothing else in the provider
// changes behaviour.  DestroyedImplementation / FinalClose are no-ops because
// no instance was ever created, and CWsGraphicDrawer's destructor only reaches
// DestroyedImplementation when iDtor_ID_Key != KNullUid (it stays KNullUid).
#include <e32std.h>
#include <e32base.h>
#include "ecom.h"

TAny* REComSession::CreateImplementationL(TUid, TInt, const TAny*)
	{
	return NULL;
	}

TAny* REComSession::CreateImplementationL(TUid, TInt, const TAny*,
										  const TEComResolverParams&)
	{
	return NULL;
	}

void REComSession::DestroyedImplementation(TUid)
	{
	}

void REComSession::FinalClose()
	{
	}
