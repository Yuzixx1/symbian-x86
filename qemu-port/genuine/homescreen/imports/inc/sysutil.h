// sysutil.h -- PORT SUBSTITUTE for the S60 SysUtil static helpers.
#ifndef __HS_SYSUTIL_H__
#define __HS_SYSUTIL_H__

#include <e32base.h>
#include <f32file.h>

class SysUtil
    {
public:
    IMPORT_C static TBool DiskSpaceBelowCriticalLevelL(RFs* aFs, TInt64 aBytes,
                                                       TInt aDrive);
    };

#endif // __HS_SYSUTIL_H__
