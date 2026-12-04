/* versioninfo.h -- substitute for the platform version info header.  The
   genuine component (platformver) is not present in this workspace; this
   substitute declares only the API surface AknsSrvChunkMaintainer.cpp uses:
   VersionInfo::GetVersion.  The body is a port stub (zero-returning), never
   skin-server logic. */
#ifndef VERSIONINFO_H__
#define VERSIONINFO_H__

#include <e32std.h>

namespace VersionInfo
    {

    struct TPlatformVersion
        {
        TInt iMajorVersion;
        TInt iMinorVersion;
        };

    IMPORT_C TInt GetVersion( TPlatformVersion& aPlatformVersion );

    } // namespace VersionInfo

#endif // VERSIONINFO_H__
