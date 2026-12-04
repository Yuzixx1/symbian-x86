// apadef.h -- PORT GLUE, not upstream source.
//
// APPARC application-framework defs.  The app architecture sources are not in
// this tree (no appsupport clone), but CEikAppUi, CEikProcess, CEikDocument and
// CEikLibrary are genuine APPARC clients, so the handful of defs they name are
// declared here.  Declaration only; bodies are link stubs.
#ifndef __APADEF_H_STUB__
#define __APADEF_H_STUB__

#include <e32std.h>
#include <e32base.h>

class TApaAppInfo;

/** Command an application is launched with (APPARC). */
enum TApaCommand
	{
	EApaCommandOpen = 0,
	EApaCommandViewActivate,
	EApaCommandCreate,
	EApaCommandRun,
	EApaCommandBackground,
	EApaCommandOpenAsNew,
	EApaCommandViewActivateOnNewFile,
	EApaCommandBackgroundAndWithoutViews,
	EApaCommandRunWithoutViews,
	};

/** Application capabilities / embeddability attributes (APPARC). */
class TApaAppCapability
	{
public:
	enum TAppAttribFlags
		{
		EAppAttribBuiltIntoRom = 0x01,
		EAppAttribControlPanelItem = 0x02,
		};

	enum TEmbeddability
		{
		ENotEmbeddable = 0,
		EEmbeddable,
		EEmbeddableOnly,
		EEmbeddableUiOrStandAlone,
		EEmbeddableUiNotStandAlone,
		};

public:
	TEmbeddability iEmbeddability;
	TUint iAppAttrib;

	IMPORT_C static void CopyCapability(const TApaAppInfo& aInfo,
	                                    TApaAppCapability& aCapability);
	// The real SDK's TPckgBuf<T> derives from T, so `*aBuffer` was directly
	// usable as a T.  This port's e32cmn.h TPckgBuf is a plain aligned
	// descriptor, so the copy is a template over the source type doing a real
	// byte copy of the capability struct (not a stub: it copies).
	template <class TSource>
	static void CopyCapability(TDes8& aTarget, const TSource& aSource)
		{
		const TInt n = Min(aTarget.MaxLength(), (TInt)sizeof(TApaAppCapability));
		aTarget.Copy(REINTERPRET_CAST(const TUint8*, &aSource), n);
		}
	IMPORT_C void SetAppCapability(const TApaAppCapability& aCapability);

	TBool iAppIsHidden;
	TBool iLaunchInBackground;
	};

/** App-arc system events (APPARC): the environment forwards them to the app. */
typedef TInt TApaSystemEvent;

const TUid KUidPictureTypeDoor = {0x101F6F1E};
const TUid KUidAppDllDoc = {0x10003A12};

const TApaSystemEvent EApaSystemEventShutdown = 0x0401;
const TApaSystemEvent EApaSystemEventSecureShutdown = 0x0402;
const TApaSystemEvent EApaSystemEventBroughtToForeground = 0x0403;
const TApaSystemEvent EApaSystemEventScreenDeviceChange = 0x0404;

const TApaSystemEvent KApaSystemEventsWithPowerMgmtCapabilityStart = 0x0401;
const TApaSystemEvent KApaSystemEventsWithPowerMgmtCapabilityEnd = 0x04FF;

/** Map-switch message uids carried by the app-arc system event tail (APPARC). */
const TUid KUidApaMessageSwitchOpenFile = {0x10281A20};
const TInt KUidApaMessageSwitchOpenFileValue = 1;
const TInt KMaxApaMessageSwitchValue = 0x7FFF;
const TUid KUidApaMessageSwitchCreateFile = {0x10281A21};
const TInt KUidApaMessageSwitchCreateFileValue = 2;

/** Extension of an application's ini file (APPARC). */
_LIT(KIniFileExtension, ".ini");

/** Application full name (APPARC). */
typedef TBuf<256> TAppFullName;

/** Packaged app capability used by CEikApplication (APPARC). */
typedef TPckgBuf<TApaAppCapability> TApaAppCapabilityBuf;

/** App-arc "file not found in app list" style status values. */
enum TApaAppEntry
	{
	EApaNotEmbedded = 0,
	};

#endif // __APADEF_H_STUB__
