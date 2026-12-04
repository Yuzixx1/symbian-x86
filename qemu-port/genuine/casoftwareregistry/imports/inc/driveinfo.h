/* driveinfo.h -- PORT SUBSTITUTE (owned by genuine/casoftwareregistry).
 * Only the default-drive queries the unmodified casoftwareregistry sources
 * use are carried here; the enum ordering mirrors the genuine ossrv
 * driveinfo.h surface.  Bodies live in imports/hb_stubs.cpp and fail
 * closed (KErrNotFound: no drive registry is consulted). */
#ifndef __CASOFTWAREREGISTRY_DRIVEINFO_H__
#define __CASOFTWAREREGISTRY_DRIVEINFO_H__

#include <e32def.h>
#include <f32file.h>

namespace DriveInfo
    {
    enum TDefaultDrives
        {
        EDefaultRom = 0,
        EDefaultRam,
        EDefaultMassStorage,
        EDefaultRemovableMassStorage,
        EDefaultPhoneMemory
        };

    enum TDriveAttribute
        {
        EDriveAttributeRemote = 0,
        EDriveAttributeInternal = 2,
        EDriveAttributeRemovable = 4,
        EDriveInUse = 8
        };

    IMPORT_C TInt GetDefaultDrive( TDefaultDrives aDefaultDrive,
            TInt& aDrive );
    IMPORT_C TInt GetDefaultDrive( TDefaultDrives aDefaultDrive,
            TChar& aDrive );
    }

#endif // __CASOFTWAREREGISTRY_DRIVEINFO_H__
