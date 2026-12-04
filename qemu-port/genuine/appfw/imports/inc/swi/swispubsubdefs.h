// swi/swispubsubdefs.h -- SUBSTITUTE for the SWI (software install) publish &
// subscribe definitions.  PORT GLUE, not upstream source.
//
// The SWI component is not in this tree: apfile/apinstallationmonitor.h includes
// <swi/swispubsubdefs.h> and apfile/apinstallationmonitor.cpp reads the software
// install state through RProperty with the keys below, but neither the header
// nor the component it belongs to (softwareinstaller) was part of this drop.
//
// Only the values APPSERV's installation monitor names are declared here.  They
// are PLACEHOLDER VALUES: the published numeric values live in the absent
// header and cannot be checked against this tree.  That is sound for this image
// because the port has no software-installer process publishing that property
// either -- RProperty::Get on these keys reports KErrNotFound, the monitor's
// InstallationInProgress() answers EFalse, and the app-list server simply never
// sees an install/uninstall event.
#ifndef __SWISPUBSUBDEFS_H_STUB__
#define __SWISPUBSUBDEFS_H_STUB__

#include <e32std.h>

namespace Swi
	{
	/** System-category property key carrying the software-install state.
	    RProperty keys are TUints (the category is the TUid), so this is the
	    key VALUE, unlike the TUid constants of the same family. */
	const TUint KUidSoftwareInstallKey = 0x101F8A64;

	/** Bits of the state word that name the operation. */
	const TUint KSwisOperationMask       = 0x0000000F;
	/** Bits of the state word that name the operation status. */
	const TUint KSwisOperationStatusMask = 0x000000F0;

	enum TSwisOperation
		{
		ESwisNone      = 0,
		ESwisInstall   = 1,
		ESwisUninstall = 2
		};

	enum TSwisStatus
		{
		ESwisStatusNone        = 0,
		ESwisStatusInProgress  = 0x10,
		ESwisStatusComplete    = 0x20,
		ESwisStatusFailed      = 0x30
		};
	}

#endif // __SWISPUBSUBDEFS_H_STUB__
