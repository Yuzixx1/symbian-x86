// ecom_stub.cpp -- link-only stub for ECOM (the plugin framework).
//
// FNTSTORE.MMP links ecom.lib; the genuine fontstore itself does not call
// REComSession (rasterisers and shapers are *installed* by FBSERV through
// CFontStore::InstallRasterizerL), but keep the stub here so any ECOM
// dependency introduced by the substitute headers resolves inside this
// image's own imports/ tree and nowhere else.  Every query reports
// KErrNotSupported, exactly as genuine/ecom_stub behaviour in genuine/fbs.
#include <e32std.h>
#include <e32base.h>
#include <ecom/ecom.h>

void REComSession::ListImplementationsL(TUid, RImplInfoPtrArray&)
	{ User::Leave(KErrNotSupported); }

void REComSession::ListImplementationsL(TUid, const TEComResolverParams&,
		TUid, RImplInfoPtrArray&)
	{ User::Leave(KErrNotSupported); }

void REComSession::FinalClose()
	{ }

TAny* REComSession::CreateImplementationL(TUid, TInt)
	{
	// No ECOM registry exists in this port, so no plug-in implementation can
	// be instantiated (see the stub rationale at the top of this file).
	User::Leave(KErrNotSupported);
	return 0;
	}

void REComSession::DestroyedImplementation(TUid)
	{ }
