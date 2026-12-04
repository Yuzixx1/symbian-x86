// lbsposition.h -- PORT SUBSTITUTE (genuine/avkon/imports/inc).  The Location
// Acquisition (LBS) framework is not in this workspace's package set; AvKon's
// only use is the opaque TPosition value passed through query controls.
#ifndef __AK_LBSPOSITION_SUBSTITUTE_H__
#define __AK_LBSPOSITION_SUBSTITUTE_H__

#include <e32std.h>
#include <e32base.h>

class TCoordinate
    {
public:
    IMPORT_C TCoordinate(TReal64 aLatitude, TReal64 aLongitude);
    IMPORT_C TReal64 Latitude() const;
    IMPORT_C TReal64 Longitude() const;
    };

class TLocality : public TCoordinate
    {
public:
    IMPORT_C TLocality(const TCoordinate& aCoordinate, TReal32 aAltitude);
    IMPORT_C TReal32 Altitude() const;
    };

class TPosition
    {
public:
    IMPORT_C TPosition();
    IMPORT_C TPosition(const TLocality& aLocality, const TTime& aTime);
    IMPORT_C void SetCoordinate(TReal64 aLatitude, TReal64 aLongitude,
                                TReal32 aAltitude = 0.0);
    IMPORT_C void GetCoordinate(TReal64& aLatitude, TReal64& aLongitude,
                                TReal64& aAltitude) const;
    // CAknLocationEditor formats the individual coordinate fields.
    IMPORT_C TReal64 Latitude() const;
    IMPORT_C TReal64 Longitude() const;
    IMPORT_C TReal32 Altitude() const;
    };

#endif // __AK_LBSPOSITION_SUBSTITUTE_H__
