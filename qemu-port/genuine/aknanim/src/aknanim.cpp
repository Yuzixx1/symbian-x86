/* aknanim.cpp -- minimal WSERV anim DLL for the AVKON key-sound plugin slot.
 * NOT Symbian source: a port shim, in the style of genuine/clocka/src/.
 *
 * Why this file exists
 * --------------------
 * CEikServAppUi::ConstructL's key-sound step (genuine EIKSRVUI.CPP:1059,
 * patched port copy at genuine/eikalert/patched/EIKSRVUI.CPP:1059) loads the
 * AVKON key-sound anim DLL into the window server:
 *
 *     iAknAnimDll->Load(KAnimDllFileName)      "AknAnimDll.Dll"
 *         -> RAnimDll::Load -> CWsAnimDll::LoadL (ANIMDLL.CPP:853-876)
 *            RLibrary::Load("\AknAnimDll.Dll")
 *
 * The ph24b boot measured the miss: `LOADER-SHIM: ELoadLibrary \AknAnimDll.Dll
 * r=-1` right between the [SRVUITRACE] iAknAnimDll markers; the genuine caller
 * ignores Load's return, so the unbound anim-dll handle then reaches
 * RAnim::Construct -> CWsAnimDll::CreateInstanceL, whose HandleToObj miss
 * panics the AppUiServer thread with WSERV 3 (EWservPanicHandle,
 * w32cmd.h:2049) -- killing !EikAppUiServer's publisher.
 *
 * The genuine AknAnimDll (uifw/AvKon/animdllsrc/AknAnimDll.cpp + 1025-line
 * AknAnimKeySound.cpp, mmp UID 0x10003B22 0x100056E0, TARGETTYPE ani) cannot
 * bind on this port: it links HWRMLightClient.lib and tactileclickplugin.lib
 * (CHWRMLight, MTactileFeedbackServer -- libraries this port does not carry,
 * and their hardware/tactile backends do not exist).  This shim therefore
 * satisfies the same genuine WSERV-side contract CLOCKA satisfies
 * (CWsAnimDll::LoadL: load succeeds, uid2 == KWservAnimDllUid 0x10003B22,
 * ordinal 1 == CreateCAnimDllL), but -- unlike CLOCKA, whose instance is
 * never requested -- EIKSRVUI immediately requests an EAnimKeySound instance
 * (RAknAnimKeySound::ConstructL -> RAnim::Construct(win, EAnimKeySound)),
 * so the factory returns a genuine-interface CWindowAnim whose every
 * operation is a benign no-op:
 *
 *   CWindowAnim::ConstructL(TAny*, TBool)  -> succeeds, draws nothing
 *   CAnim::CommandReplyL(aOpcode, aArgs)   -> KErrNone (the KeySoundServer
 *                                             thread's pushes are accepted)
 *   CAnim::Command / Animate / Redraw /
 *   FocusChanged / HandleNotification      -> no-ops
 *   MEventHandler::OfferRawEvent           -> EFalse (events flow on)
 *
 * The genuine client code keeps its genuine call sites untouched; key
 * sounds are simply never audibly played on this port.
 */

#include <e32std.h>
#include <e32base.h>
#include <w32adll.h>

/* TAknAnimType::EAnimKeySound == 0 (classicui_plat/avkon_anim_dll_api/inc/
 * AknAnimDllStd.h:37).  Matched by value, not by including the avkon header:
 * the shim must not drag avkon headers into the window-server process. */
static const TInt KAknAnimKeySoundType = 0;

class CAknKeySoundAnimShim : public CWindowAnim
	{
public:
	/* CWindowAnim pure virtual (W32ADLL.H:933): server-side construction.
	 * aArgs is the client RAnim::Construct descriptor payload (empty here);
	 * aHasFocus is the parent window group's focus state.  Draw nothing. */
	virtual void ConstructL(TAny* /*aArgs*/, TBool /*aHasFocus*/)
		{
		}

	/* CWindowAnim pure virtuals: redraw/focus are irrelevant for a
	 * zero-extent, shadow-disabled control window. */
	virtual void Redraw()
		{
		}
	virtual void FocusChanged(TBool /*aState*/)
		{
		}

	/* CAnim pure virtuals: accept every client command (the KeySoundServer
	 * thread pushes context/sound info via RAnim::CommandReply), perform
	 * no animation, never eat raw events. */
	virtual TInt CommandReplyL(TInt /*aOpcode*/, TAny* /*aArgs*/)
		{
		return KErrNone;
		}
	virtual void Command(TInt /*aOpcode*/, TAny* /*aArgs*/)
		{
		}
	virtual void Animate(TDateTime* /*aDateTime*/)
		{
		}
	virtual TBool OfferRawEvent(const TRawEvent& /*aRawEvent*/)
		{
		return EFalse;
		}
	};

class CAknAnimDllShim : public CAnimDll
	{
public:
	/* CAnimDll pure virtual (W32ADLL.H:1082).  EAnimKeySound instances get
	 * the no-op anim; any other type gets the same loud KErrNotSupported
	 * leave CLOCKA uses, so an unexpected future client fails honestly
	 * inside the window server's trap instead of silently faking. */
	virtual CAnim* CreateInstanceL(TInt aType)
		{
		if (aType != KAknAnimKeySoundType)
			{
			User::Leave(KErrNotSupported);
			}
		return new(ELeave) CAknKeySoundAnimShim();
		}
	};

/* Ordinal 1: the factory CWsAnimDll::LoadL looks up (ANIMDLL.CPP:870-872,
 * typedef CreateCAnimDll in SERVER/w32cmd.h:74); extern "C" so the export
 * name is stable -- WSERV binds by ordinal, matching the genuine ROM
 * image's positional export directory. */
extern "C" EXPORT_C CAnimDll* CreateCAnimDllL()
	{
	return new(ELeave) CAknAnimDllShim();
	}
