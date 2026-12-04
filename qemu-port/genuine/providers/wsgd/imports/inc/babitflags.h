// babitflags.h -- SUBSTITUTE for the SDK BAFL bit-flags header.
//
// BAFL is not in this tree (no babitflags.h anywhere under kernelhwsrv/ or
// upstream-symbian/), but two genuine headers here include it:
//
//   windowserver/inc/W32STD.H          TBitFlags parameters of
//                                      RWindowBase::OverrideEffects /
//                                      RWsSession::RegisterEffect
//   windowserver/inc/Graphics/openwfc/wsdisplaymapping.h
//                                      TBitFlags32 SetSizeModeExtent context
//
// and graphicsutils/commongraphicsheaders/inc/displayconfiguration.inl uses
// the SDK class surface (Set/Clear/ClearAll/IsSet/Value/SetValue/==), so
// TBitFlags32 is a 32-bit flag-word *class*, not a typedef.
//
// This is the port's own declaration of that surface: same member names and
// bit-of-value semantics, inline so no BAFL implementation is needed.  The
// only layout requirement is the 4-byte word itself.
#ifndef __BABITFLAGS_H_STUB__
#define __BABITFLAGS_H_STUB__

#include <e32std.h>

class TBitFlags32
	{
public:
	TBitFlags32(TUint32 aValue = 0) : iValue(aValue) {}
	operator TUint32() const { return iValue; }

	TUint32 Value() const { return iValue; }
	void SetValue(TUint32 aValue) { iValue = aValue; }
	void Set(TInt aBit) { iValue |= BitMask(aBit); }
	void Clear(TInt aBit) { iValue &= ~BitMask(aBit); }
	void Toggle(TInt aBit) { iValue ^= BitMask(aBit); }
	void ClearAll() { iValue = 0; }
	void SetAll() { iValue = 0xFFFFFFFFu; }
	TBool IsSet(TInt aBit) const { return (iValue & BitMask(aBit)) != 0; }
	TBool IsClear(TInt aBit) const { return (iValue & BitMask(aBit)) == 0; }

	TBool operator==(const TBitFlags32& aOther) const { return iValue == aOther.iValue; }
	TBool operator!=(const TBitFlags32& aOther) const { return iValue != aOther.iValue; }

private:
	static TUint32 BitMask(TInt aBit) { return (TUint32)1 << aBit; }
	TUint32 iValue;
	};

// The SDK's sibling flag word, used by BAFL file-store APIs.  Nothing in the
// window-server sources calls through it; the name is carried for source
// compatibility only.
class TBitFlags
	{
public:
	TBitFlags(TUint32 aValue = 0) : iFlags(aValue) {}
	operator TUint32() const { return iFlags.Value(); }
	TUint32 Value() const { return iFlags.Value(); }
	void SetValue(TUint32 aValue) { iFlags.SetValue(aValue); }
	void Set(TInt aBit) { iFlags.Set(aBit); }
	void Clear(TInt aBit) { iFlags.Clear(aBit); }
	void ClearAll() { iFlags.ClearAll(); }
	TBool IsSet(TInt aBit) const { return iFlags.IsSet(aBit); }
private:
	TBitFlags32 iFlags;
	};

#endif // __BABITFLAGS_H_STUB__
