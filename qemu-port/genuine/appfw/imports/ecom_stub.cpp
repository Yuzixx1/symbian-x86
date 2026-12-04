// ecom_stub.cpp -- ECOM (plug-in framework) client bodies for the genuine
// APLIST build.  PORT GLUE, not Symbian source.
//
// ECOM's own source IS in this tree (oss.FCL.sf.os.ossrv/lowlevellibsandfws/
// pluginfw), and EComu.def gives the ordinals, so APLIST would normally carry a
// PE2 import block for it.  It does not, for one measured reason: APLIST needs
// nine provider DLLs (euser, efsrv, fbscli, bafl, apparc, apfile, apgrfx, apmime,
// apserv) and the port loader accepts at most eight import blocks
// (variant/qemu_variant.h KE32MaxImportDlls = 8, enforced by
// tools/elf2e32.py:64 and genuine/pack_multi.py).  ECOM contributes the fewest
// slots -- exactly the two below -- so it is the one that moves out of the
// import section, and its bodies live here until a chunk lands ECOM.DLL
// (docs/ULTIMATE_GOAL_DESKTOP.md lists ECOM as available genuine source).
//
// Behaviour: no plug-in framework is registered, so creating an implementation
// leaves KErrNotFound and there is nothing to destroy.  APLIST uses this only
// through the icon loader (CApaIconLoader resolves an icon engine plug-in), so
// the honest consequence is "no ECOM icon engines", not silent corruption.
#include <e32std.h>
#include <e32base.h>
#include <ecom.h>
#include <e32cmn.h>

// CI8: (interface Uid, key offset, construction parameters, resolver params) --
// the overload CApaIconLoader/CApaAppInfoReader resolve an icon engine with.
EXPORT_C TAny* REComSession::CreateImplementationL(TUid aInterfaceUid,
												   TInt32 aKeyOffset,
												   TAny* aConstructionParameters,
												   const TEComResolverParams& aResolutionParameters)
	{
	(void)aInterfaceUid;
	(void)aKeyOffset;
	(void)aConstructionParameters;
	(void)aResolutionParameters;
	User::Leave(KErrNotFound);
	return 0;
	}

EXPORT_C void REComSession::DestroyedImplementation(TUid aInstanceKey)
	{
	(void)aInstanceKey;
	}

// The session interface the app-list server uses to watch for plug-in changes
// (CApaEComMonitor).  With no plug-in framework, opening a session succeeds
// with nothing behind it, and the change notification is never requested, so
// the monitor stays idle instead of spinning on a failing request.
static REComSession sEComSession;

EXPORT_C REComSession& REComSession::OpenL()
	{
	return sEComSession;
	}

EXPORT_C void REComSession::Close()
	{
	}

EXPORT_C void REComSession::FinalClose()
	{
	}

EXPORT_C void REComSession::NotifyOnChange(TRequestStatus& aStatus)
	{
	TRequestStatus* status=&aStatus;
	User::RequestComplete(status,KErrNotSupported);
	}

EXPORT_C void REComSession::CancelNotifyOnChange(TRequestStatus& aStatus)
	{
	(void)aStatus;
	}

EXPORT_C REComSession::REComSession()
	{
	}

// ---------------------------------------------------------------------------
// appfw additions: the two REComSession forms the appfw sources use that the
// aplist icon-loader path does not.
// ---------------------------------------------------------------------------

// apaapp.cpp / ApLaunchChecker.cpp: construct an embedded application (or
// launch-checker) plug-in by interface UID.  No plug-in framework is
// registered, so this leaves KErrNotFound -- embedded ECOM applications and
// launch checkers are simply absent, not silently broken.
EXPORT_C TAny* REComSession::CreateImplementationL(TUid aInterfaceUid,
												   TInt32 aKeyOffset)
	{
	(void)aInterfaceUid;
	(void)aKeyOffset;
	User::Leave(KErrNotFound);
	return 0;
	}

// apaapp.cpp / APRuleBased.CPP: list the implementations of an interface.
// None are registered, so the list is returned empty and the callers (file-
// embedded applications, rule-based non-native apps) correctly find none.
EXPORT_C void REComSession::ListImplementationsL(TUid aInterfaceUid,
								 RPointerArray<CImplementationInformation>& aImplInfoArray)
	{
	(void)aInterfaceUid;
	aImplInfoArray.ResetAndDestroy();
	}
