// lbsposition.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The Location
// Acquisition (LBS) framework is not in this workspace's package set; AvKon's
// only use is the opaque TPosition value passed through query controls.
#ifndef __AK_LBSPOSITION_SUBSTITUTE_H__
#define __AK_LBSPOSITION_SUBSTITUTE_H__

#include <e32std.h>

class TPosition
    {
public:
    IMPORT_C TPosition();
    IMPORT_C void SetCoordinate(TReal64 aLatitude, TReal64 aLongitude,
                                TReal32 aAltitude = 0.0);
    IMPORT_C void GetCoordinate(TReal64& aLatitude, TReal64& aLongitude,
                                TReal64& aAltitude) const;
    };

#endif // __AK_LBSPOSITION_SUBSTITUTE_H__
