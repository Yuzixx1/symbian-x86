/*
 * rcomp host-build shim: minimal stand-in for the Symbian SDK <e32uid.h>.
 *
 * The genuine imglib/e32uid/e32uid.cpp includes "e32uid.h" for the checked-UID
 * declarations below; the values themselves come from that unmodified source.
 *
 * Port glue only -- no checksum logic lives here.
 */

#ifndef RCOMP_SHIM_E32UID_H
#define RCOMP_SHIM_E32UID_H

#include <e32std.h>

const TInt KMaxCheckedUid = 3;

void Crc(unsigned short& aCrc, const void* aPtr, int aLength);
UINT checkSum(const void* aPtr);

#endif // RCOMP_SHIM_E32UID_H
