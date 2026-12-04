/*
 * rcomp host-build shim: minimal stand-in for the Symbian SDK <e32std.h>.
 *
 * imglib/e32uid/e32uid.cpp and uidcrc.cpp only need TUid, TUidType,
 * TCheckedUid and the fixed-width integer typedefs. Declaring them here lets
 * the genuine CRC/checksum code compile unchanged on a Linux host; the layout
 * is the documented one (TUidType = 3 x 32-bit, TCheckedUid = that + TUint).
 *
 * Port glue only -- no checksum logic lives here.
 */

#ifndef RCOMP_SHIM_E32STD_H
#define RCOMP_SHIM_E32STD_H

typedef unsigned int TUint;
typedef unsigned int TUint32;
typedef int TInt;
typedef unsigned int UINT;

struct TUid
	{
	TUint32 iUid;
	static TUid Uid(TUint aUid) { TUid u; u.iUid = aUid; return u; }
	int operator==(const TUid& aUid) const;
	int operator!=(const TUid& aUid) const;
	};

class TUidType
	{
public:
	TUidType();
	TUidType(TUid aUid1);
	TUidType(TUid aUid1, TUid aUid2);
	TUidType(TUid aUid1, TUid aUid2, TUid aUid3);

	int operator==(const TUidType& aUidType) const;
	int operator!=(const TUidType& aUidType) const;
	const TUid& operator[](int anIndex) const;

	TUid MostDerived() const;
	int IsValid() const;
	int IsPresent(TUid aUid) const;

public:
	TUid iUid[3];
	};

class TCheckedUid
	{
public:
	TCheckedUid();
	TCheckedUid(const TUidType& aUidType);

	void Set(const TUidType& aUidType);
	TUint Check() const;

private:
	TUidType iType;
	TUint iCheck;
	};

// The SDK publishes KNullUid as an extern const TUid; a per-TU constant is
// equivalent here because nothing takes its address.
static const TUid KNullUid = { 0 };

#endif // RCOMP_SHIM_E32STD_H
