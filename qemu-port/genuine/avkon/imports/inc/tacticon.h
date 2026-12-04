// tacticon.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The Tactile
// Feedback Server client (RTacticon) is not in this workspace's package set;
// the surface below is what AknQueryControl.cpp uses.
#ifndef __AK_TACTICON_SUBSTITUTE_H__
#define __AK_TACTICON_SUBSTITUTE_H__

#include <e32std.h>
#include <e32base.h>

enum TTacticonType
    {
    ENeutralTacticon = 0,
    EPositiveTacticon,
    ENegativeTacticon,
    };

class RTacticon : public RSessionBase
    {
public:
    IMPORT_C RTacticon();
    IMPORT_C TInt Connect();
    IMPORT_C void Close();
    IMPORT_C TInt PlayTacticon(TTacticonType aType);
    };

#endif // __AK_TACTICON_SUBSTITUTE_H__
