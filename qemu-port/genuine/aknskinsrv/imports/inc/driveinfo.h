/* driveinfo.h -- PORT SUBSTITUTE for the S60 DriveInfo API, extended variant
   for the AknSkinSrv build.  The genuine component is not in this workspace;
   this substitute extends the homescreen/caappscanner substitutes with the
   surface AknSkinSrv's sources use (GetDriveStatus, TDriveFlag,
   EDefaultPhoneMemory, EDefaultSystem).  Pinned into this chunk's generated
   include tree ahead of the casefold loop, so this file wins the
   <driveinfo.h> include slot.  GetDriveStatus is a port stub that returns
   zero (no flags set), so the flag values only need to be self-consistent
   within this image. */
#ifndef __AKNSKINSRV_DRIVEINFO_H__
#define __AKNSKINSRV_DRIVEINFO_H__

#include <e32def.h>
#include <f32file.h>

namespace DriveInfo
    {
    enum TDefaultDrive
        {
        EDefaultRom = 1,
        EDefaultRam = 2,
        EDefaultPhoneMemory = 3,
        EDefaultMassStorage = 4,
        EDefaultUsbMmc = 5,
        EDefaultSystem = 6,
        EDefaultRemovableMassStorage = 7,
        EDefaultReadOnlyMassStorage = 8,
        EDefaultNotPresent = 9
        };

    enum TDriveFlag
        {
        EDriveRemote = 64,
        EDriveInternal = 16,
        EDriveRemovable = 32,
        EDriveExternallyMountable = 256
        };

    IMPORT_C TInt GetDefaultDrive( TDefaultDrive aDefaultDrive, TInt& aDrive );
    IMPORT_C TInt GetDriveStatus( RFs& aFs, TInt aDrive, TUint& aStatus );
    IMPORT_C TInt GetUserVisibleDrives( RFs& aFs, TDriveList& aDriveList,
            TInt& aNumVisible );
    }

#endif // __AKNSKINSRV_DRIVEINFO_H__
