// pathinfo.h -- PORT SUBSTITUTE (owned by genuine/caappscanner).
#ifndef __PATHINFO_H__
#define __PATHINFO_H__
#include <f32file.h>
class PathInfo
    {
public:
    IMPORT_C static TPtrC PhoneMemoryRootPath();
    IMPORT_C static TPtrC MemoryCardRootPath();
    };
#endif
