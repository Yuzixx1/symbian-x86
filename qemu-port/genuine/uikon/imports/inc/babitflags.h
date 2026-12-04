// babitflags.h -- PORT GLUE, not upstream source.
//
// Genuine BAFL TBitFlags, byte-for-byte identical in layout and behaviour to
// upstream-symbian/oss.FCL.sf.os.ossrv/lowlevellibsandfws/apputils/inc/Babitflags.h
// (read-only).  It used to be a declaration-only stub with TUint32 iFlags[8]
// (32 bytes); the genuine type is TBitFlagsT<TUint32>, ONE 4-byte word.  The
// 28-byte difference shifted CEikonEnv::iExtension from its genuine offset
// +0x138 to +0x154 in every UIKON image built with this tree.  EIKCORE's
// SetExtension wrote the CAknEnv pointer at +0x154, but the genuine
// LafNew.CPP (compiled with AVKON's genuine Babitflags.h) reads Extension()
// at +0x138 on the PostCoeEnvConstructL event, so CAknEnv::ConstructL was
// entered with a bogus this and faulted in ResolveCurrentUiZoom reading
// iEikonEnv.  Keeping this header ABI-identical to the genuine one is the
// fix; the inline bodies are the genuine ones, so no link stubs are needed.
#ifndef __BABITFLAGS_H_STUB__
#define __BABITFLAGS_H_STUB__

#include <e32std.h>

template <class T>
class TBitFlagsT
	{
public:
	inline TBitFlagsT();
	inline TBitFlagsT(T aFlags);
	inline TBitFlagsT(const TBitFlagsT& aFlags);

	inline void SetAll();
	inline void ClearAll();
	inline void Set(TInt aFlagIndex);
	inline void Clear(TInt aFlagIndex);
	inline void Assign(TInt aFlagIndex, TBool aValue);
	inline void Toggle(TInt aFlagIndex);

	inline TBool operator[](TInt aFlagIndex) const;
	inline TBitFlagsT& operator=(const TBitFlagsT& aFlags);
	inline TBool operator==(const TBitFlagsT& aFlags);

	inline TBool IsSet(TInt aFlagIndex) const;
	inline TBool IsClear(TInt aFlagIndex) const;
	inline T Value() const { return iFlags; }
	inline void SetValue(T aFlags) { iFlags = aFlags; }
private:
	inline T FlagMask(TInt aFlagIndex) const;
public:
	T iFlags;
	};

typedef TBitFlagsT<TUint8> TBitFlags8;
typedef TBitFlagsT<TUint16> TBitFlags16;
typedef TBitFlagsT<TUint32> TBitFlags32;
typedef TBitFlags32 TBitFlags;

template <class T>
inline TBitFlagsT<T>::TBitFlagsT() : iFlags(T(0)) {}
template <class T>
inline TBitFlagsT<T>::TBitFlagsT(T aFlags) : iFlags(aFlags) {}
template <class T>
inline TBitFlagsT<T>::TBitFlagsT(const TBitFlagsT<T>& aFlags) : iFlags(aFlags.iFlags) {}
template <class T>
inline T TBitFlagsT<T>::FlagMask(TInt aFlagIndex) const
	{ return T(T(1)<<aFlagIndex); }
template <class T>
inline TBool TBitFlagsT<T>::IsSet(TInt aFlagIndex) const
	{
	if (aFlagIndex <= ((sizeof(T)<<3)-1))
		return iFlags & FlagMask(aFlagIndex);
	return EFalse;
	}
template <class T>
inline TBool TBitFlagsT<T>::IsClear(TInt aFlagIndex) const
	{ return !IsSet(aFlagIndex); }
template <class T>
inline void TBitFlagsT<T>::Set(TInt aFlagIndex)
	{ iFlags = T(iFlags | FlagMask(aFlagIndex)); }
template <class T>
inline void TBitFlagsT<T>::Clear(TInt aFlagIndex)
	{ iFlags = T(iFlags & ~(FlagMask(aFlagIndex))); }
template <class T>
inline void TBitFlagsT<T>::Assign(TInt aFlagIndex, TBool aVal)
	{ if (aVal) Set(aFlagIndex); else Clear(aFlagIndex); }
template <class T>
inline void TBitFlagsT<T>::Toggle(TInt aFlagIndex)
	{ iFlags = T(iFlags^FlagMask(aFlagIndex)); }
template <class T>
inline TBool TBitFlagsT<T>::operator[](TInt aFlagIndex) const
	{ return IsSet(aFlagIndex); }
template <class T>
inline TBitFlagsT<T>& TBitFlagsT<T>::operator=(const TBitFlagsT<T>& aFlags)
	{ iFlags = aFlags.iFlags; return *this; }
template <class T>
inline TBool TBitFlagsT<T>::operator==(const TBitFlagsT<T>& aFlags)
	{ return iFlags == aFlags.Value(); }
template <class T>
inline void TBitFlagsT<T>::SetAll()
	{ iFlags = T(~(T(0))); }
template <class T>
inline void TBitFlagsT<T>::ClearAll()
	{ iFlags = T(0); }

#endif // __BABITFLAGS_H_STUB__
