// driveinfo.h -- PORT SUBSTITUTE for the S60 DriveInfo API (see
// oss.FCL.sf.os.ossrv/.../pluginfw for the genuine component; it is not in
// this workspace).  Only what the unmodified contentstorage sources use.
#ifndef __HS_DRIVEINFO_H__
#define __HS_DRIVEINFO_H__

#include <e32def.h>

namespace DriveInfo
    {
    enum TDefaultDrive
        {
        EDefaultSystemDrive,
        EDefaultRemovableMassStorage,
        };

    IMPORT_C TInt GetDefaultDrive(TDefaultDrive aDefaultDrive, TInt& aDrive);
    }

#endif // __HS_DRIVEINFO_H__
