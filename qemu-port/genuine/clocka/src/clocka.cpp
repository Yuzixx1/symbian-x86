/* clocka.cpp -- minimal WSERV anim DLL for the EIKON clock/message window.
 * NOT Symbian source: a port shim, in the style of genuine/providers/.
 *
 * Why this file exists
 * --------------------
 * CEikonEnv::ConstructL's final step, InitInfoMsgL() (EIKENV.CPP:1333 ->
 * CEikMsgWin::ConstructL, eikmsg.CPP:100), loads the LAF-named clock anim
 * DLL into the window server and leaves if the load fails:
 *
 *     CEikonEnv::ClockDllL()           EIKENV.CPP:1680
 *         iClockDll->Load(LafEnv::ClockDllName())
 *     LafEnv::ClockDllName()           uiklaf/src/lafenv.cpp:895
 *         "Z:\\SYSTEM\\LIBS\\CLOCKA.DLL" (hardware spelling, __WINS__ off)
 *
 * The measured boot (cdlecore1) dies exactly there: User::Leave(-1) at
 * CEikonEnv::ClockDllL()+0x5d because no CLOCKA.DLL is staged.
 *
 * The genuine 5800 ROM copy (SYM.ROM Sys\Bin\ClockA.dll, uid2 0x10003b22,
 * uid3 0x10000196) is an ARM image and cannot run on this x86 port, and no
 * upstream-symbian repository carries CLOCKA's source (grep over all clones
 * finds only the name in uiklaf/src/lafenv.cpp:895-902).  The genuine
 * WSERV-side contract the DLL must satisfy is small and public
 * (ANIMDLL.CPP CWsAnimDll::LoadL:853-876):
 *
 *   1. RLibrary::Load("Z:\SYSTEM\LIBS\CLOCKA.DLL") succeeds (this port's
 *      Z:->C: bridge resolves it against C:\system\libs\clocka.dll).
 *   2. uid[1] == KWservAnimDllUid == 0x10003B22 (W32ADLL.H
 *      KWservAnimDllUidValue16).
 *   3. Ordinal 1 is a CreateCAnimDll factory returning a CAnimDll*.
 *
 * This shim implements the genuine CAnimDll interface (W32ADLL.H:1062, the
 * same interface the upstream anim-dll template MINANIM.CPP derives from)
 * with a factory whose CreateInstanceL() leaves KErrNotSupported.  On this
 * port no instance is ever requested: RMessageWindow -- the clock DLL's
 * only client in this construction path -- is a link stub
 * (genuine/uikon/imports/inc/messagewindow.h, eikcore_stubs.S), so
 * CWsAnimDll::CreateInstanceL (ANIMDLL.CPP:827) never runs.  Should a real
 * client appear later, it gets a loud KErrNotSupported leave from the
 * window server's trap, not a silent fake animation.
 */

#include <e32std.h>
#include <e32base.h>
#include <w32adll.h>

class CClockAnimDll : public CAnimDll
	{
public:
	/* CAnimDll pure virtual (W32ADLL.H:1091).  Never called on this port:
	 * the only RAnimDll::Load client in the CEikMsgWin chain constructs an
	 * RMessageWindow, which is a port stub. */
	virtual CAnim* CreateInstanceL(TInt aType);
	};

CAnim* CClockAnimDll::CreateInstanceL(TInt /*aType*/)
	{
	User::Leave(KErrNotSupported);
	return NULL;
	}

/* Ordinal 1: the factory CWsAnimDll::LoadL looks up
 * (ANIMDLL.CPP:870-872, typedef CreateCAnimDll in SERVER/w32cmd.h:74).
 * extern "C" so the export name is stable; WSERV binds by ordinal, not by
 * name, matching the genuine ROM image's positional export directory. */
extern "C" EXPORT_C CAnimDll* CreateCAnimDllL()
	{
	return new(ELeave) CClockAnimDll();
	}
