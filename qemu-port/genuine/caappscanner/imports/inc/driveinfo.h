// driveinfo.h -- PORT SUBSTITUTE.
//
// Only the default-drive query caappscanner uses is carried here; the enum
// and the two statics mirror ossrv's genuine DriveInfo API surface.
#ifndef __CAAPPSCANNER_DRIVEINFO_H__
#define __CAAPPSCANNER_DRIVEINFO_H__

#include <e32def.h>
#include <f32file.h>

namespace DriveInfo
    {
    enum TDefaultDrives
        {
        EDefaultRom = 0,
        EDefaultRam,
        EDefaultMassStorage,
        EDefaultRemovableMassStorage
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
    IMPORT_C TInt GetDriveStatus( RFs& aFs, TInt aDrive, TUint& aStatus );
    }

#endif // __CAAPPSCANNER_DRIVEINFO_H__
