// Host shim for Symbian e32std.h/e32cmn.h/e32capability.h — minimal subset
// needed by the genuine centralrepository host-conversion sources (creconv).
// Descriptor, TLex, TTime and TSecurityPolicy semantics follow the genuine
// kernelhwsrv/kernel/eka/include headers (e32des16.h, e32std.h, e32cmn.h,
// e32capability.h).
#ifndef __E32STD_H_SHIM__
#define __E32STD_H_SHIM__

#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <cctype>

#include "e32def.h"

// CleanupStack push hook (defined in e32base.h; used by HBufC NewLC here)
void ShimCleanupPushL(void* aPtr);
void ShimCleanupPushL(const void* aPtr);

// ---------------------------------------------------------------------------
// TRadix (genuine e32const.h)
enum TRadix { EBinary=2, EOctal=8, EDecimal=10, EHex=16 };

// ---------------------------------------------------------------------------
// TChar
class TChar
	{
public:
	inline TChar() : iChar(0) {}
	inline TChar(TInt aChar) : iChar((TUint)aChar) {}
	inline TChar(TUint aChar) : iChar(aChar) {}
	inline TChar(TText aChar) : iChar(aChar) {}
	inline TChar(char aChar) : iChar((unsigned char)aChar) {}
	inline operator TUint() const { return iChar; }
	inline TUint16 operator*() const { return (TUint16)iChar; }
	inline TBool operator==(const TChar& aC) const { return iChar == aC.iChar; }
	inline TBool operator!=(const TChar& aC) const { return iChar != aC.iChar; }
	inline TBool operator==(char aC) const { return iChar == (TUint8)aC; }
	inline TBool operator!=(char aC) const { return iChar != (TUint8)aC; }
	inline TChar GetLowerCase() const
		{ return TChar(iChar < 128 ? (TInt)tolower((int)iChar) : (TInt)iChar); }
	inline TChar GetUpperCase() const
		{ return TChar(iChar < 128 ? (TInt)toupper((int)iChar) : (TInt)iChar); }
	inline TBool IsDigit() const { return iChar < 128 && isdigit((int)iChar) != 0; }
	inline TBool IsAlpha() const { return iChar < 128 && isalpha((int)iChar) != 0; }
	inline TBool IsSpace() const { return iChar < 128 && isspace((int)iChar) != 0; }
private:
	TUint iChar;
	};

// ---------------------------------------------------------------------------
// 8-bit descriptors
class TDesC8;
class TDes8;
class HBufC8;

class TDesC8
	{
public:
	inline TDesC8() : iLength(0), iPtr(0) {}
	inline TDesC8(TInt aLength, const TUint8* aPtr) : iLength(aLength), iPtr(aPtr) {}
	inline TInt Length() const { return iLength; }
	inline TInt Size() const { return iLength; }
	inline const TUint8* Ptr() const { return iPtr; }
	inline const TUint8& operator[](TInt anIndex) const { return iPtr[anIndex]; }
	TInt Compare(const TDesC8& aDes) const
		{
		TInt len = iLength < aDes.iLength ? iLength : aDes.iLength;
		if (len > 0)
			{
			int r = memcmp(iPtr, aDes.iPtr, (size_t)len);
			if (r)
				return r < 0 ? -1 : 1;
			}
		return iLength - aDes.iLength;
		}
	TInt Locate(TUint8 aChar) const
		{
		for (TInt i = 0; i < iLength; i++)
			if (iPtr[i] == aChar)
				return i;
		return KErrNotFound;
		}
	TInt Find(const TDesC8& aDes) const
		{
		if (aDes.iLength == 0)
			return 0;
		if (aDes.iLength > iLength)
			return KErrNotFound;
		for (TInt i = 0; i <= iLength - aDes.iLength; i++)
			if (memcmp(iPtr + i, aDes.iPtr, (size_t)aDes.iLength) == 0)
				return i;
		return KErrNotFound;
		}
	TBool operator==(const TDesC8& aDes) const { return Compare(aDes) == 0; }
	TBool operator!=(const TDesC8& aDes) const { return Compare(aDes) != 0; }
	HBufC8* Alloc() const;
	HBufC8* AllocL() const;
	HBufC8* AllocLC() const;
protected:
	TInt iLength;
	const TUint8* iPtr;
	};

class TDes8 : public TDesC8
	{
public:
	inline TDes8() : TDesC8(), iMaxLength(0) {}
	inline TDes8(TInt aLength, TUint8* aPtr, TInt aMaxLength)
		: TDesC8(aLength, aPtr), iMaxLength(aMaxLength) {}
	inline TInt MaxLength() const { return iMaxLength; }
	inline TInt MaxFree() const { return iMaxLength - iLength; }
	inline TUint8* Ptr() { return (TUint8*)iPtr; }
	inline TUint8& operator[](TInt anIndex) { return ((TUint8*)iPtr)[anIndex]; }
	inline void SetLength(TInt aLength) { iLength = aLength; }
	inline void Set(const TUint8* aBuf, TInt aLength, TInt aMaxLength)
		{ iPtr = aBuf; iLength = aLength; iMaxLength = aMaxLength; }
	void Zero() { iLength = 0; }
	void FillZ() { if (iLength > 0) memset((void*)iPtr, 0, (size_t)iLength); iLength = 0; }
	void Copy(const TDesC8& aDes)
		{
		TInt len = aDes.Length() < iMaxLength ? aDes.Length() : iMaxLength;
		memcpy((void*)iPtr, aDes.Ptr(), (size_t)len);
		iLength = len;
		}
	void Copy(const TUint8* aBuf, TInt aLength)
		{
		TInt len = aLength < iMaxLength ? aLength : iMaxLength;
		memcpy((void*)iPtr, aBuf, (size_t)len);
		iLength = len;
		}
	void Copy(const char* aString)
		{
		TInt len = (TInt)strlen(aString);
		Copy((const TUint8*)aString, len);
		}
	void Append(const TDesC8& aDes)
		{
		TInt len = aDes.Length() < MaxFree() ? aDes.Length() : MaxFree();
		memcpy((void*)(iPtr + iLength), aDes.Ptr(), (size_t)len);
		iLength += len;
		}
	void Append(const TUint8* aBuf, TInt aLength)
		{
		TInt len = aLength < MaxFree() ? aLength : MaxFree();
		memcpy((void*)(iPtr + iLength), aBuf, (size_t)len);
		iLength += len;
		}
	void Append(TUint8 aChar)
		{
		if (MaxFree() > 0)
			{
			((TUint8*)iPtr)[iLength] = aChar;
			iLength++;
			}
		}
	void Append(TChar aChar) { Append((TUint8)aChar.operator TUint()); }
	void operator=(const TDesC8& aDes) { Copy(aDes); }
	void AppendNum(TInt aVal) { char b[32]; snprintf(b, sizeof(b), "%d", aVal); Append((const TUint8*)b, (TInt)strlen(b)); }
	void AppendNum(TUint aVal) { char b[32]; snprintf(b, sizeof(b), "%u", aVal); Append((const TUint8*)b, (TInt)strlen(b)); }
	void AppendNum(TUint aVal, TRadix aRadix)
		{
		char b[80];
		const char* fmt = (aRadix == EHex) ? "%X" : (aRadix == EDecimal) ? "%u" : (aRadix == EOctal) ? "%o" : "";
		snprintf(b, sizeof(b), fmt, aVal);
		Append((const TUint8*)b, (TInt)strlen(b));
		}
	void AppendNumFixedWidth(TUint aVal, TRadix aRadix, TInt aWidth)
		{
		char b[80];
		const char* fmt = (aRadix == EHex) ? "%0*X" : (aRadix == EDecimal) ? "%0*u" : (aRadix == EOctal) ? "%0*o" : "%0*d";
		snprintf(b, sizeof(b), fmt, (int)aWidth, aVal);
		Append((const TUint8*)b, (TInt)strlen(b));
		}
protected:
	TInt iMaxLength;
	};

class TPtrC8 : public TDesC8
	{
public:
	inline TPtrC8() : TDesC8() {}
	inline TPtrC8(const TUint8* aBuf, TInt aLength) : TDesC8(aLength, aBuf) {}
	inline TPtrC8(const TUint8* aString) : TDesC8((TInt)strlen((const char*)aString), aString) {}
	inline TPtrC8(const TDesC8& aDes) : TDesC8(aDes.Length(), aDes.Ptr()) {}
	inline void Set(const TUint8* aBuf, TInt aLength) { iPtr = aBuf; iLength = aLength; }
	};

class TPtr8 : public TDes8
	{
public:
	inline TPtr8() : TDes8() {}
	inline TPtr8(TUint8* aBuf, TInt aLength, TInt aMaxLength) : TDes8(aLength, aBuf, aMaxLength) {}
	inline TPtr8(const TDes8& aDes) : TDes8(aDes.Length(), (TUint8*)aDes.TDesC8::Ptr(), aDes.MaxLength()) {}
	};

template <TInt S>
class TBuf8 : public TDes8
	{
public:
	inline TBuf8() : TDes8(0, iBuf, S) {}
	inline TBuf8(const TDesC8& aDes) : TDes8(0, iBuf, S) { Copy(aDes); }
	inline TBuf8& operator=(const TDesC8& aDes) { Copy(aDes); return *this; }
private:
	TUint8 iBuf[S];
	};

// ---------------------------------------------------------------------------
// Heap descriptors. Genuine HBufC owns its buffer; on host it is malloc'd.
// Stream variants (NewL(RReadStream&,TInt)) are declared here and defined
// in s32strm.h (genuine: declared in s32strm.h too).
class RReadStream;

class HBufC8 : public TDesC8
	{
public:
	HBufC8(TInt aLength) : TDesC8(0, 0), iMaxLength(aLength < 0 ? 0 : aLength)
		{
		iData = (TUint8*)malloc((size_t)(iMaxLength > 0 ? iMaxLength : 1));
		iPtr = iData;
		iLength = 0;
		}
	~HBufC8() { free(iData); }
	static HBufC8* New(TInt aLength) { return new HBufC8(aLength); }
	static HBufC8* NewL(TInt aLength);
	static HBufC8* NewLC(TInt aLength);
	static HBufC8* NewMax(TInt aLength) { return new HBufC8(aLength); }
	static HBufC8* NewMaxL(TInt aLength);
	static HBufC8* NewMaxLC(TInt aLength);
	static HBufC8* NewL(RReadStream& aStream, TInt aMaxLength);
	static HBufC8* NewLC(RReadStream& aStream, TInt aMaxLength);
	class TPtr8 Des() const
		{
		return TPtr8(iData, iLength, iMaxLength);
		}
	void SetLength(TInt aLength) { iLength = aLength; }
	HBufC8& operator=(const TDesC8& aDes)
		{
		ReAlloc(aDes.Length());
		memcpy(iData, aDes.Ptr(), (size_t)aDes.Length());
		iLength = aDes.Length();
		return *this;
		}
	HBufC8& operator=(const TUint8* aString)
		{
		TInt len = (TInt)strlen((const char*)aString);
		ReAlloc(len);
		memcpy(iData, aString, (size_t)len);
		iLength = len;
		return *this;
		}
	HBufC8* Alloc() const { HBufC8* p = new HBufC8(iLength); if (p) { memcpy(p->iData, iPtr, (size_t)iLength); p->iLength = iLength; } return p; }
	HBufC8* AllocL() const;
	HBufC8* AllocLC() const;
	void ReAlloc(TInt aMaxLength)
		{
		if (aMaxLength > iMaxLength)
			{
			iData = (TUint8*)realloc(iData, (size_t)aMaxLength);
			iMaxLength = aMaxLength;
			iPtr = iData;
			}
		}
private:
	TUint8* iData;
	TInt iMaxLength;
	};

// ---------------------------------------------------------------------------
// 16-bit descriptors
class TDesC16;
class TDes16;
class HBufC16;
typedef TDesC16 TDesC;
typedef TDes16 TDes;

class TDesC16
	{
public:
	inline TDesC16() : iLength(0), iPtr(0) {}
	inline TDesC16(TInt aLength, const TText* aPtr) : iLength(aLength), iPtr(aPtr) {}
	inline TInt Length() const { return iLength; }
	inline TInt Size() const { return iLength * 2; }
	inline const TText* Ptr() const { return iPtr; }
	inline const TText& operator[](TInt anIndex) const { return iPtr[anIndex]; }
	TInt Compare(const TDesC16& aDes) const
		{
		TInt len = iLength < aDes.iLength ? iLength : aDes.iLength;
		for (TInt i = 0; i < len; i++)
			{
			if (iPtr[i] < aDes.iPtr[i])
				return -1;
			if (iPtr[i] > aDes.iPtr[i])
				return 1;
			}
		return iLength - aDes.iLength;
		}
	TInt Locate(TText aChar) const
		{
		for (TInt i = 0; i < iLength; i++)
			if (iPtr[i] == aChar)
				return i;
		return KErrNotFound;
		}
	TInt Find(const TDesC16& aDes) const
		{
		if (aDes.iLength == 0)
			return 0;
		if (aDes.iLength > iLength)
			return KErrNotFound;
		for (TInt i = 0; i <= iLength - aDes.iLength; i++)
			{
			TInt j = 0;
			while (j < aDes.iLength && iPtr[i + j] == aDes.iPtr[j]) j++;
			if (j == aDes.iLength)
				return i;
			}
		return KErrNotFound;
		}
	TBool operator==(const TDesC16& aDes) const { return Compare(aDes) == 0; }
	TBool operator!=(const TDesC16& aDes) const { return Compare(aDes) != 0; }
	HBufC16* Alloc() const;
	HBufC16* AllocL() const;
	HBufC16* AllocLC() const;
protected:
	TInt iLength;
	const TText* iPtr;
	};

class TDes16 : public TDesC16
	{
public:
	inline TDes16() : TDesC16(), iMaxLength(0) {}
	inline TDes16(TInt aLength, TText* aPtr, TInt aMaxLength)
		: TDesC16(aLength, aPtr), iMaxLength(aMaxLength) {}
	inline TInt MaxLength() const { return iMaxLength; }
	inline TInt MaxFree() const { return iMaxLength - iLength; }
	inline TText* Ptr() { return (TText*)iPtr; }
	inline TText& operator[](TInt anIndex) { return ((TText*)iPtr)[anIndex]; }
	inline void SetLength(TInt aLength) { iLength = aLength; }
	inline void Set(const TText* aBuf, TInt aLength, TInt aMaxLength)
		{ iPtr = aBuf; iLength = aLength; iMaxLength = aMaxLength; }
	void Zero() { iLength = 0; }
	void FillZ() { if (iLength > 0) memset((void*)iPtr, 0, (size_t)(iLength * 2)); iLength = 0; }
	void Copy(const TDesC16& aDes)
		{
		TInt len = aDes.Length() < iMaxLength ? aDes.Length() : iMaxLength;
		memcpy((void*)iPtr, aDes.Ptr(), (size_t)(len * 2));
		iLength = len;
		}
	void Copy(const TDesC8& aDes)
		{
		TInt len = aDes.Length() < iMaxLength ? aDes.Length() : iMaxLength;
		for (TInt i = 0; i < len; i++)
			((TText*)iPtr)[i] = (TText)aDes.Ptr()[i];
		iLength = len;
		}
	void Copy(const TText* aBuf, TInt aLength)
		{
		TInt len = aLength < iMaxLength ? aLength : iMaxLength;
		memcpy((void*)iPtr, aBuf, (size_t)(len * 2));
		iLength = len;
		}
	void Copy(const char* aString)
		{
		TInt len = (TInt)strlen(aString);
		if (len > iMaxLength) len = iMaxLength;
		for (TInt i = 0; i < len; i++)
			((TText*)iPtr)[i] = (TText)(unsigned char)aString[i];
		iLength = len;
		}
	// CopyLC: copy + fold to lower case (genuine e32des16.h)
	void CopyLC(const TDesC16& aDes)
		{
		Copy(aDes);
		TText* p = (TText*)iPtr;
		for (TInt i = 0; i < iLength; i++)
			{
			TText c = p[i];
			if (c < 128)
				p[i] = (TText)tolower((int)c);
			}
		}
	void Append(const TDesC16& aDes)
		{
		TInt len = aDes.Length() < MaxFree() ? aDes.Length() : MaxFree();
		memcpy((void*)(iPtr + iLength), aDes.Ptr(), (size_t)(len * 2));
		iLength += len;
		}
	void Append(const TText* aBuf, TInt aLength)
		{
		TInt len = aLength < MaxFree() ? aLength : MaxFree();
		memcpy((void*)(iPtr + iLength), aBuf, (size_t)(len * 2));
		iLength += len;
		}
	void Append(TText aChar)
		{
		if (MaxFree() > 0)
			{
			((TText*)iPtr)[iLength] = aChar;
			iLength++;
			}
		}
	void Append(TChar aChar) { Append((TText)aChar.operator TUint()); }
	void Append(char aChar) { Append((TText)(unsigned char)aChar); }
	void LowerCase()
		{
		TText* p = (TText*)iPtr;
		for (TInt i = 0; i < iLength; i++)
			if (p[i] < 128)
				p[i] = (TText)tolower((int)p[i]);
		}
	void UpperCase()
		{
		TText* p = (TText*)iPtr;
		for (TInt i = 0; i < iLength; i++)
			if (p[i] < 128)
				p[i] = (TText)toupper((int)p[i]);
		}
	void AppendNum(TInt aVal) { char b[32]; snprintf(b, sizeof(b), "%d", aVal); Copy8Append(b); }
	void AppendNum(TUint aVal) { char b[32]; snprintf(b, sizeof(b), "%u", aVal); Copy8Append(b); }
	void AppendNum(TInt64 aVal) { char b[48]; snprintf(b, sizeof(b), "%lld", (long long)aVal); Copy8Append(b); }
	void AppendNum(TUint aVal, TRadix aRadix)
		{
		char b[80];
		const char* fmt = (aRadix == EHex) ? "%X" : (aRadix == EDecimal) ? "%u" : (aRadix == EOctal) ? "%o" : "";
		snprintf(b, sizeof(b), fmt, aVal);
		Copy8Append(b);
		}
	void AppendNum(TInt aVal, TRadix aRadix)
		{
		if (aRadix == EHex)
			AppendNum((TUint)aVal, EHex);
		else
			AppendNum(aVal);
		}
	void AppendNumFixedWidth(TUint aVal, TRadix aRadix, TInt aWidth)
		{
		char b[80];
		const char* fmt = (aRadix == EHex) ? "%0*X" : (aRadix == EDecimal) ? "%0*u" : (aRadix == EOctal) ? "%0*o" : "%0*d";
		snprintf(b, sizeof(b), fmt, (int)aWidth, aVal);
		Copy8Append(b);
		}
	void AppendNum(TReal aVal, const struct TRealFormat& aFmt);
	void Num(TInt aVal) { Zero(); AppendNum(aVal); }
	void Num(TUint aVal) { Zero(); AppendNum(aVal); }
	void Num(TInt64 aVal) { Zero(); AppendNum(aVal); }
	void Num(TReal aVal, const struct TRealFormat& aFmt) { Zero(); AppendNum(aVal, aFmt); }
	void NumFixedWidth(TUint aVal, TRadix aRadix, TInt aWidth) { Zero(); AppendNumFixedWidth(aVal, aRadix, aWidth); }
	void Format(const TDesC16& aFmt, ...);
	void AppendFormat(const TDesC16& aFmt, ...);
	void DoFormat(TInt aOffset, const TDesC16& aFmt, va_list aArgs);
	void Replace(TInt aPos, TInt aLength, const TDesC16& aDes);
	void Trim() { while (iLength > 0 && ((TText*)iPtr)[iLength - 1] == (TText)' ') iLength--; }
	void TrimAll();
protected:
	void Copy8Append(const char* aStr);
	TInt iMaxLength;
	};

class TPtrC16 : public TDesC16
	{
public:
	inline TPtrC16() : TDesC16() {}
	inline TPtrC16(const TText* aBuf, TInt aLength) : TDesC16(aLength, aBuf) {}
	inline TPtrC16(const TText* aString) { iPtr = aString; iLength = 0; while (aString[iLength]) iLength++; }
	inline TPtrC16(const TDesC16& aDes) : TDesC16(aDes.Length(), aDes.Ptr()) {}
	inline void Set(const TText* aBuf, TInt aLength) { iPtr = aBuf; iLength = aLength; }
	};
typedef TPtrC16 TPtrC;

class TPtr16 : public TDes16
	{
public:
	inline TPtr16() : TDes16() {}
	inline TPtr16(TText* aBuf, TInt aLength, TInt aMaxLength) : TDes16(aLength, aBuf, aMaxLength) {}
	inline TPtr16(const TDes16& aDes) : TDes16(aDes.Length(), (TText*)aDes.TDesC16::Ptr(), aDes.MaxLength()) {}
	inline TPtr16& operator=(const TDesC16& aDes) { Copy(aDes); return *this; }
	};
typedef TPtr16 TPtr;

template <TInt S>
class TBuf16 : public TDes16
	{
public:
	inline TBuf16() : TDes16(0, iBuf, S) {}
	inline TBuf16(TInt aLength) : TDes16(aLength < S ? aLength : S, iBuf, S) {}
	inline TBuf16(const TDesC16& aDes) : TDes16(0, iBuf, S) { Copy(aDes); }
	inline TBuf16(const TDesC8& aDes) : TDes16(0, iBuf, S) { Copy(aDes); }
	inline TBuf16& operator=(const TDesC16& aDes) { Copy(aDes); return *this; }
private:
	TText iBuf[S];
	};
template <TInt S> using TBuf = TBuf16<S>;

class HBufC16 : public TDesC16
	{
public:
	HBufC16(TInt aLength) : TDesC16(0, 0), iMaxLength(aLength < 0 ? 0 : aLength)
		{
		iData = (TText*)malloc((size_t)((iMaxLength > 0 ? iMaxLength : 1) * 2));
		iPtr = iData;
		iLength = 0;
		}
	~HBufC16() { free(iData); }
	static HBufC16* NewL(TInt aLength);
	static HBufC16* NewLC(TInt aLength);
	static HBufC16* NewMaxLC(TInt aLength) { return NewLC(aLength); }
	class TPtr16 Des() const { return TPtr16(iData, iLength, iMaxLength); }
	void SetLength(TInt aLength) { iLength = aLength; }
private:
	TText* iData;
	TInt iMaxLength;
	};
typedef HBufC16 HBufC;

// KNullDesC8 / KNullDesC16
static const TPtrC8 KNullDesC8((const TUint8*)"", 0);
static const TPtrC16 KNullDesC16((const TText*)L"", 0);

// ---------------------------------------------------------------------------
// _LIT / _L literal support. A literal is a 16-bit descriptor whose content
// is built from the narrow literal at static initialisation (ASCII/Latin-1).
template <TInt S>
class TLitC16 : public TDesC16
	{
public:
	TLitC16(const char (&aStr)[S])
		{
		iBuf[0] = 0;
		iPtr = iBuf;
		iLength = S - 1;
		for (TInt i = 0; i < S - 1; i++)
			iBuf[i] = (TText)(unsigned char)aStr[i];
		iBuf[S - 1] = 0;
		}
	inline const TDesC16* operator&() const { return this; }
	inline const TDesC16& operator()() const { return *this; }
private:
	TText iBuf[S];
	};

#define _LIT(name, s) static const ::TLitC16<sizeof(s)> name((s))

// _L: each use creates a distinct temporary with its own 16-bit buffer
template <TInt S>
class TStackLitC16
	{
public:
	TStackLitC16(const char (&aStr)[S])
		{
		iLength = S - 1;
		for (TInt i = 0; i < S - 1; i++)
			iBuf[i] = (TText)(unsigned char)aStr[i];
		}
	operator TPtrC16() const { return TPtrC16(iBuf, iLength); }
private:
	TInt iLength;
	TText iBuf[S];
	};

#define _L(s) (::TStackLitC16<sizeof(s)>(s))

#define _L8(s) ::TPtrC8((const TUint8*)(s), sizeof(s) - 1)
#define _LIT8(name, s) static const ::TPtrC8 name((const TUint8*)(s), sizeof(s) - 1)


// ---------------------------------------------------------------------------
// TRealFormat (genuine e32std.h; defaults from e32const.h)
const TInt KRealFormatFixed      = 1;
const TInt KRealFormatExponent   = 2;
const TInt KRealFormatGeneral    = 3;
const TInt KRealFormatNoExponent = 4;
const TInt KRealFormatCalculator  = 5;
const TInt KExtraSpaceForSign    = 0x100;
const TInt KAllowThreeDigitExp   = 0x200;
const TInt KDoNotUseTriads       = 0x400;
const TInt KUseSigFigs           = 0x800;
const TInt KGeneralLimit         = 0x1000;
const TInt KDefaultRealWidth     = 20;

struct TRealFormat
	{
	inline TRealFormat()
		: iType(KRealFormatFixed), iWidth(KDefaultRealWidth), iPlaces(6), iTriad(0), iTriadLen(0) {}
	inline TRealFormat(TInt aWidth)
		: iType(KRealFormatFixed), iWidth(aWidth), iPlaces(6), iTriad(0), iTriadLen(0) {}
	inline TRealFormat(TInt aWidth, TInt aDecimalPlaces)
		: iType(KRealFormatFixed), iWidth(aWidth), iPlaces(aDecimalPlaces), iTriad(0), iTriadLen(0) {}
	TInt iType;
	TInt iWidth;
	TInt iPlaces;
	TText iTriad;
	TInt iTriadLen;
	};

// ---------------------------------------------------------------------------
// User / Mem / Panic
class User
	{
public:
	static void Leave(TInt aReason) { throw ::SymbianLeave(aReason); }
	static void LeaveIfError(TInt aError) { if (aReasonIsLeave(aError)) throw ::SymbianLeave(aError); }
	static void LeaveNoMemory() { throw ::SymbianLeave(KErrNoMemory); }
	static TInt LeaveIfNull(TAny* aPtr) { if (!aPtr) throw ::SymbianLeave(KErrNoMemory); return 0; }
	static void Panic(const TDesC16& aCategory, TInt aReason)
		{
		fprintf(stderr, "PANIC: ");
		for (TInt i = 0; i < aCategory.Length(); i++)
			fputc((int)aCategory.Ptr()[i], stderr);
		fprintf(stderr, " %d\n", aReason);
		abort();
		}
	static TUint Collate(TUint aChar) { return aChar; }
	static TInt UTCOffset() { return 0; }
private:
	static bool aReasonIsLeave(TInt aError) { return aError < 0; }
	};

class Mem
	{
public:
	static void FillZ(TAny* aTrg, TInt aLength) { memset(aTrg, 0, (size_t)aLength); }
	static void Copy(TAny* aTrg, const TAny* aSrc, TInt aLength) { memcpy(aTrg, aSrc, (size_t)aLength); }
	static void Move(TAny* aTrg, const TAny* aSrc, TInt aLength) { memmove(aTrg, aSrc, (size_t)aLength); }
	static TInt Compare(const TUint8* aLeft, TInt aLeftLength, const TUint8* aRight, TInt aRightLength)
		{
		TInt len = aLeftLength < aRightLength ? aLeftLength : aRightLength;
		if (len > 0)
			{
			int r = memcmp(aLeft, aRight, (size_t)len);
			if (r)
				return r < 0 ? -1 : 1;
			}
		return aLeftLength - aRightLength;
		}
	static TInt Compare(const TUint16* aLeft, TInt aLeftLength, const TUint16* aRight, TInt aRightLength)
		{
		TInt len = aLeftLength < aRightLength ? aLeftLength : aRightLength;
		for (TInt i = 0; i < len; i++)
			{
			if (aLeft[i] < aRight[i]) return -1;
			if (aLeft[i] > aRight[i]) return 1;
			}
		return aLeftLength - aRightLength;
		}
	};

// ---------------------------------------------------------------------------
// Capabilities (genuine e32capability.h)
enum TCapability
	{
	ECapabilityTCB = 0,
	ECapabilityCommDD = 1,
	ECapabilityPowerMgmt = 2,
	ECapabilityMultimediaDD = 3,
	ECapabilityReadDeviceData = 4,
	ECapabilityWriteDeviceData = 5,
	ECapabilityDRM = 6,
	ECapabilityTrustedUI = 7,
	ECapabilityProtServ = 8,
	ECapabilityDiskAdmin = 9,
	ECapabilityNetworkControl = 10,
	ECapabilityAllFiles = 11,
	ECapabilitySwEvent = 12,
	ECapabilityNetworkServices = 13,
	ECapabilityLocalServices = 14,
	ECapabilityReadUserData = 15,
	ECapabilityWriteUserData = 16,
	ECapabilityLocation = 17,
	ECapabilitySurroundingsDD = 18,
	ECapabilityUserEnvironment = 19,
	ECapability_Limit,
	ECapability_HardLimit = 255,
	ECapability_None = -1,
	ECapability_Denied = -2
	};

// Genuine canonical names (kernelhwsrv t_capsup.cpp TestCapabilityNames)
static const char* const CapabilityNames[ECapability_Limit] =
	{
	"TCB", "CommDD", "PowerMgmt", "MultimediaDD", "ReadDeviceData",
	"WriteDeviceData", "DRM", "TrustedUI", "ProtServ", "DiskAdmin",
	"NetworkControl", "AllFiles", "SwEvent", "NetworkServices", "LocalServices",
	"ReadUserData", "WriteUserData", "Location", "SurroundingsDD", "UserEnvironment"
	};

typedef TUint32 TSecureId;
typedef TUint32 TVendorId;

// ---------------------------------------------------------------------------
// TSecurityPolicy (genuine e32cmn.h: 8-byte package, iCaps 0xff = none)
class TCompiledSecurityPolicy;

class TSecurityPolicy
	{
public:
	enum TSecPolicyType { EAlwaysFail = 0, EAlwaysPass = 1 };
	enum TType
		{
		ETypeFail = 0,
		ETypePass = 1,
		ETypeC3 = 2,
		ETypeC7 = 3,
		ETypeS3 = 4,
		ETypeV3 = 5,
		ETypeLimit
		};
	inline TSecurityPolicy() : iType(ETypeFail), iSecureId(0)
		{ iCaps[0] = iCaps[1] = iCaps[2] = 0xff; }
	inline TSecurityPolicy(TSecPolicyType aType) : iType((TUint8)aType), iSecureId(0)
		{ iCaps[0] = iCaps[1] = iCaps[2] = 0xff; }
	inline TSecurityPolicy(TCapability aCap1, TCapability aCap2 = ECapability_None, TCapability aCap3 = ECapability_None)
		: iType(ETypeC3), iSecureId(0)
		{ ConstructAndCheck3(aCap1, aCap2, aCap3); }
	inline TSecurityPolicy(TCapability aCap1, TCapability aCap2, TCapability aCap3,
		TCapability aCap4, TCapability aCap5, TCapability aCap6, TCapability aCap7)
		: iType(ETypeC7), iSecureId(0)
		{
		iCaps[0] = iCaps[1] = iCaps[2] = 0xff;
		iExtraCaps[0] = iExtraCaps[1] = iExtraCaps[2] = iExtraCaps[3] = 0xff;
		SetCap7(aCap1); SetCap7(aCap2); SetCap7(aCap3);
		SetCap7(aCap4); SetCap7(aCap5); SetCap7(aCap6); SetCap7(aCap7);
		}
	inline TSecurityPolicy(TSecureId aSecureId, TCapability aCap1 = ECapability_None,
		TCapability aCap2 = ECapability_None, TCapability aCap3 = ECapability_None)
		: iType(ETypeS3), iSecureId(aSecureId)
		{ ConstructAndCheck3(aCap1, aCap2, aCap3); }
	TInt Set(const TDesC8& aDes)
		{
		if (aDes.Length() != (TInt)sizeof(TSecurityPolicy) || aDes[0] >= ETypeLimit)
			return KErrArgument;
		memcpy((void*)this, aDes.Ptr(), sizeof(TSecurityPolicy));
		return KErrNone;
		}
	class TPtrC8 Package() const
		{
		return TPtrC8((const TUint8*)this, (TInt)sizeof(TSecurityPolicy));
		}
	TBool Check(TSecureId /*aSecureId*/, TUint32 /*aCaps*/) const { return EFalse; }
	friend class ::TCompiledSecurityPolicy;
private:
	inline void ConstructAndCheck3(TCapability aCap1, TCapability aCap2, TCapability aCap3)
		{
		iCaps[0] = iCaps[1] = iCaps[2] = 0xff;
		SetCap3(aCap1); SetCap3(aCap2); SetCap3(aCap3);
		}
	inline void SetCap3(TCapability aCap)
		{
		if (aCap >= 0)
			{
			for (TInt i = 0; i < 3; i++)
				if (iCaps[i] == 0xff) { iCaps[i] = (TUint8)aCap; return; }
			}
		}
	inline void SetCap7(TCapability aCap)
		{
		if (aCap >= 0)
			{
			for (TInt i = 0; i < 3; i++)
				if (iCaps[i] == 0xff) { iCaps[i] = (TUint8)aCap; return; }
			for (TInt i = 0; i < 4; i++)
				if (iExtraCaps[i] == 0xff) { iExtraCaps[i] = (TUint8)aCap; return; }
			}
		}
	TUint8 iType;
	TUint8 iCaps[3];
	union
		{
		TUint32 iSecureId;
		TUint32 iVendorId;
		TUint8 iExtraCaps[4];
		};
	};

// ---------------------------------------------------------------------------
// TTime (microseconds since midnight 01/01/0000, proleptic Gregorian)
class TTime
	{
public:
	inline TTime() : iMicro(0) {}
	inline TTime(TInt64 aMicro) : iMicro(aMicro) {}
	inline TTime(TInt aMicro) : iMicro(aMicro) {}
	inline TInt64 Int64() const { return iMicro; }
	inline TTime& operator=(TInt64 aMicro) { iMicro = aMicro; return *this; }
	inline TBool operator==(const TTime& aTime) const { return iMicro == aTime.iMicro; }
	inline TBool operator!=(const TTime& aTime) const { return iMicro != aTime.iMicro; }
	TInt Set(const TDesC16& aString)
		{
		// Genuine format: YYYYMMDD:HHMMSS.MMMMMM
		if (aString.Length() != 21)
			return KErrGeneral;
		const TText* p = aString.Ptr();
		TInt v[7];
		TInt pos = 0;
		static const TInt widths[7] = {4, 2, 2, 2, 2, 2, 6};
		for (TInt f = 0; f < 7; f++)
			{
			if (f == 3 && p[pos] != (TText)':')
				return KErrGeneral;
			if (f == 3)
				pos++;
			if (f == 6 && p[pos] != (TText)'.')
				return KErrGeneral;
			if (f == 6)
				pos++;
			TInt val = 0;
			for (TInt i = 0; i < widths[f]; i++)
				{
				TText c = p[pos++];
				if (c < (TText)'0' || c > (TText)'9')
					return KErrGeneral;
				val = val * 10 + (c - (TText)'0');
				}
			v[f] = val;
			}
		TInt year = v[0], month = v[1], day = v[2];
		TInt hour = v[3], min = v[4], sec = v[5], micro = v[6];
		if (month < 1 || month > 12 || day < 1 || day > 31 ||
			hour > 23 || min > 59 || sec > 59 || micro > 999999)
			return KErrGeneral;
		// days from civil (proleptic Gregorian)
		TInt yy = year;
		TInt m = month;
		TInt d = day;
		if (m <= 2) yy -= 1;
		TInt64 era = (yy >= 0 ? yy : yy - 399) / 400;
		TInt yoe = (TInt)(yy - era * 400);
		TInt doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
		TInt doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
		TInt64 days = era * 146097 + doe;
		iMicro = days * 86400000000ll +
			(TInt64)hour * 3600000000ll + (TInt64)min * 60000000ll +
			(TInt64)sec * 1000000ll + (TInt64)micro;
		return KErrNone;
		}
private:
	TInt64 iMicro;
	};

// ---------------------------------------------------------------------------
// TLex / TLexMark (genuine e32std.h semantics)
struct TLexMark
	{
	const TText* iPos;
	inline TLexMark() : iPos(0) {}
	};

class TLex
	{
public:
	inline TLex() : iNext(0), iEnd(0), iMark(0) {}
	inline TLex(const TDesC16& aDes) : iNext(aDes.Ptr()), iEnd(aDes.Ptr() + aDes.Length()), iMark(aDes.Ptr()) {}
	inline void Assign(const TDesC16& aDes) { iNext = aDes.Ptr(); iEnd = aDes.Ptr() + aDes.Length(); iMark = iNext; }
	inline TBool Eos() const { return iNext >= iEnd; }
	inline TInt Offset() const { return (TInt)(iNext - iMark); }
	TChar Peek() const { return TChar(iNext < iEnd ? (TInt)*iNext : 0); }
	TChar Get()
		{
		if (iNext < iEnd)
			return TChar((TInt)*iNext++);
		return TChar((TInt)0);
		}
	void UnGet()
		{
		// genuine: move back one character if possible
		if (iBase && iNext > iBase)
			--iNext;
		}
	void Inc() { if (iNext < iEnd) iNext++; }
	void Inc(TInt aNumber) { while (aNumber-- > 0 && iNext < iEnd) iNext++; }
	void SkipSpace()
		{
		while (iNext < iEnd && (*iNext == (TText)' ' || *iNext == (TText)'\t'))
			iNext++;
		}
	void SkipCharacters()
		{
		while (iNext < iEnd && *iNext != (TText)' ' && *iNext != (TText)'\t' &&
			   *iNext != (TText)'\r' && *iNext != (TText)'\n')
			iNext++;
		}
	inline void Mark() { iMark = iNext; }
	inline void Mark(TLexMark& aMark) const { aMark.iPos = iNext; }
	void SkipSpaceAndMark() { SkipSpace(); Mark(); }
	void SkipSpaceAndMark(TLexMark& aMark) { SkipSpace(); Mark(aMark); }
	void SkipAndMark(TInt aNumber) { Inc(aNumber); Mark(); }
	void SkipAndMark(TInt aNumber, TLexMark& aMark) { Inc(aNumber); Mark(aMark); }
	inline void UnGetToMark() { iNext = iMark; }
	void UnGetToMark(const TLexMark& aMark) { if (aMark.iPos) iNext = aMark.iPos; }
	inline TInt TokenLength() const { return (TInt)(iNext - iMark); }
	TInt TokenLength(const TLexMark& aMark) const { return aMark.iPos ? (TInt)(iNext - aMark.iPos) : 0; }
	TPtrC16 MarkedToken() const { return TPtrC16(iMark, (TInt)(iNext - iMark)); }
	TPtrC16 MarkedToken(const TLexMark& aMark) const { return TPtrC16(aMark.iPos, (TInt)(iNext - aMark.iPos)); }
	TPtrC16 Remainder() const { return TPtrC16(iNext, (TInt)(iEnd - iNext)); }
	TInt Length() const { return (TInt)(iEnd - iNext); }

	TInt Val(TInt& aVal)
		{
		const TText* p = iNext;
		bool neg = false;
		if (p < iEnd && (*p == (TText)'-' || *p == (TText)'+'))
			{ neg = (*p == (TText)'-'); p++; }
		if (p >= iEnd)
			return KErrGeneral;
		TInt64 v = 0;
		while (p < iEnd && *p >= (TText)'0' && *p <= (TText)'9')
			{ v = v * 10 + (*p - (TText)'0'); p++; if (v > 2147483648ll) return KErrGeneral; }
		if (p == iNext + (neg ? 1 : 0))
			return KErrGeneral;
		iNext = p;
		aVal = (TInt)(neg ? -v : v);
		return KErrNone;
		}
	TInt Val(TInt64& aVal)
		{
		const TText* p = iNext;
		bool neg = false;
		if (p < iEnd && (*p == (TText)'-' || *p == (TText)'+'))
			{ neg = (*p == (TText)'-'); p++; }
		if (p >= iEnd)
			return KErrGeneral;
		TInt64 v = 0;
		while (p < iEnd && *p >= (TText)'0' && *p <= (TText)'9')
			{ v = v * 10 + (*p - (TText)'0'); p++; }
		if (p == iNext + (neg ? 1 : 0))
			return KErrGeneral;
		iNext = p;
		aVal = neg ? -v : v;
		return KErrNone;
		}
	TInt Val(TUint32& aVal) { return ValU(aVal); }
	TInt Val(TUint32& aVal, TRadix aRadix)
		{
		TUint32 v = 0;
		const TText* p = iNext;
		if (p >= iEnd)
			return KErrGeneral;
		while (p < iEnd)
			{
			TInt d = Digit(*p);
			if (d < 0 || d >= (TInt)aRadix)
				break;
			v = v * (TUint32)aRadix + (TUint32)d;
			p++;
			}
		if (p == iNext)
			return KErrGeneral;
		iNext = p;
		aVal = v;
		return KErrNone;
		}
	TInt Val(TUint8& aVal, TRadix aRadix)
		{
		TUint32 v;
		TInt r = Val(v, aRadix);
		if (r == KErrNone)
			aVal = (TUint8)v;
		return r;
		}
	TInt Val(TInt& aVal, TRadix aRadix)
		{
		TUint32 v;
		TInt r = Val(v, aRadix);
		if (r == KErrNone)
			aVal = (TInt)v;
		return r;
		}
	TInt Val(TReal& aVal, TChar aPoint)
		{
		const TText* p = iNext;
		char buf[512];
		TInt n = 0;
		if (p < iEnd && (*p == (TText)'-' || *p == (TText)'+'))
			buf[n++] = (char)*p++;
		TInt digits = 0;
		while (p < iEnd && *p >= (TText)'0' && *p <= (TText)'9' && n < 500)
			{ buf[n++] = (char)*p++; digits++; }
		if (p < iEnd && (TUint)*p == aPoint.operator TUint() && n < 500)
			{ buf[n++] = '.'; p++; while (p < iEnd && *p >= (TText)'0' && *p <= (TText)'9' && n < 500) { buf[n++] = (char)*p++; digits++; } }
		if (digits == 0)
			return KErrGeneral;
		if (p < iEnd && (*p == (TText)'e' || *p == (TText)'E'))
			{
			buf[n++] = 'e'; p++;
			if (p < iEnd && (*p == (TText)'-' || *p == (TText)'+'))
				buf[n++] = (char)*p++;
			TInt ed = 0;
			while (p < iEnd && *p >= (TText)'0' && *p <= (TText)'9' && n < 500)
				{ buf[n++] = (char)*p++; ed++; }
			if (ed == 0) return KErrGeneral;
			}
		buf[n] = 0;
		char* endp = 0;
		aVal = strtod(buf, &endp);
		iNext = p;
		return KErrNone;
		}
	// genuine auto-detect: 0x -> hex, 0b -> binary, leading 0 -> octal
	TInt ValU(TUint32& aVal)
		{
		// genuine auto-detect: 0x -> hex, 0b -> binary, leading 0 -> octal
		const TText* p = iNext;
		TUint radix = 10;
		if (p + 1 < iEnd && *p == (TText)'0' &&
			(p[1] == (TText)'x' || p[1] == (TText)'X' || p[1] == (TText)'b' || p[1] == (TText)'B'))
			{
			radix = (p[1] == (TText)'x' || p[1] == (TText)'X') ? 16 : 2;
			p += 2;
			}
		else if (p < iEnd && *p == (TText)'0')
			radix = 8;
		TUint32 v = 0;
		const TText* start = p;
		while (p < iEnd)
			{
			TInt d = Digit(*p);
			if (d < 0 || d >= (TInt)radix)
				break;
			v = v * radix + (TUint32)d;
			p++;
			}
		if (p == start)
			return KErrGeneral;
		iNext = p;
		aVal = v;
		return KErrNone;
		}
private:
	static TInt Digit(TText c)
		{
		if (c >= (TText)'0' && c <= (TText)'9') return c - (TText)'0';
		if (c >= (TText)'a' && c <= (TText)'f') return c - (TText)'a' + 10;
		if (c >= (TText)'A' && c <= (TText)'F') return c - (TText)'A' + 10;
		return -1;
		}
	const TText* iStart() const { return iBase; }
	const TText* iNext;
	const TText* iEnd;
	const TText* iMark;
	const TText* iBase;
	};

// ---------------------------------------------------------------------------
// TParse (minimal: used only for transaction-file naming in CIniFileOut)
class TParse
	{
public:
	TParse() : iName((const TText*)L"", 0) {}
	TInt Set(const TDesC16& aName, const TDesC16* /*aRelated*/, const TDesC16* aExt)
		{
		iName = TPtrC16(aName.Ptr(), aName.Length());
		if (aExt)
			{
			// replace the extension: strip after the last '.', append new ext
			TInt dot = -1;
			for (TInt i = aName.Length() - 1; i >= 0; i--)
				if (aName.Ptr()[i] == (TText)'.')
					{ dot = i; break; }
			iFullName.Zero();
			const TText* p = aName.Ptr();
			TInt stem = (dot >= 0) ? dot : aName.Length();
			for (TInt i = 0; i < stem; i++)
				iFullName.Append(p[i]);
			if (dot >= 0)
				iFullName.Append((TText)'.');
			for (TInt i = 0; i < aExt->Length(); i++)
				iFullName.Append(aExt->Ptr()[i]);
			}
		else
			iFullName.Copy(aName);
		return KErrNone;
		}
	const TDesC16& FullName() const { return iFullName; }
private:
	TPtrC16 iName;
	TBuf16<1024> iFullName;
	};

// ---------------------------------------------------------------------------
// Relations for array lookup (genuine e32std.h)
template <class T>
class TIdentityRelation
	{
public:
	inline TIdentityRelation() : iIdentity(0) {}
	inline TIdentityRelation(TBool (*aIdentity)(const T&, const T&)) : iIdentity(aIdentity) {}
	inline TBool operator()(const T& aLeft, const T& aRight) const
		{ return iIdentity ? (*iIdentity)(aLeft, aRight) : EFalse; }
private:
	TBool (*iIdentity)(const T&, const T&);
	};

template <class T>
class TLinearOrder
	{
public:
	inline TLinearOrder() : iOrder(0) {}
	inline TLinearOrder(TInt (*aOrder)(const T&, const T&)) : iOrder(aOrder) {}
	inline TInt operator()(const T& aLeft, const T& aRight) const
		{ return iOrder ? (*iOrder)(aLeft, aRight) : 0; }
private:
	TInt (*iOrder)(const T&, const T&);
	};

// ---------------------------------------------------------------------------
// Out-of-line TDes16 methods (defined after TRealFormat)
inline void TDes16::Copy8Append(const char* aStr)
	{
	TInt len = (TInt)strlen(aStr);
	if (len > MaxFree())
		len = MaxFree();
	for (TInt i = 0; i < len; i++)
		((TText*)iPtr)[iLength + i] = (TText)(unsigned char)aStr[i];
	iLength += len;
	}

inline void TDes16::AppendNum(TReal aVal, const TRealFormat& aFmt)
	{
	char b[512];
	if (aFmt.iType == KRealFormatExponent || aFmt.iType == KRealFormatGeneral)
		snprintf(b, sizeof(b), "%.*g", (int)aFmt.iPlaces, aVal);
	else
		snprintf(b, sizeof(b), "%.*f", (int)aFmt.iPlaces, aVal);
	Copy8Append(b);
	}

inline void TDes16::Replace(TInt aPos, TInt aLength, const TDesC16& aDes)
	{
	if (aPos < 0 || aPos + aLength > iLength)
		return;
	TInt tail = iLength - (aPos + aLength);
	TInt rep = aDes.Length();
	if (aPos + tail + rep > iMaxLength)
		return;
	// move tail
	if (tail > 0)
		memmove((void*)(iPtr + aPos + rep), iPtr + aPos + aLength, (size_t)(tail * 2));
	if (rep > 0)
		memcpy((void*)(iPtr + aPos), aDes.Ptr(), (size_t)(rep * 2));
	iLength = aPos + rep + tail;
	}

inline void TDes16::TrimAll()
	{
	TInt s = 0;
	while (s < iLength && ((TText*)iPtr)[s] == (TText)' ') s++;
	TInt e = iLength;
	while (e > s && ((TText*)iPtr)[e - 1] == (TText)' ') e--;
	if (s > 0 || e < iLength)
		{
		TInt n = e - s;
		if (n > 0)
			memmove((void*)iPtr, iPtr + s, (size_t)(n * 2));
		iLength = n;
		}
	}

// Format/AppendFormat: implements the genuine %d %u %x %X %c %S subset used
// by the cenrep conversion code, with flags/width handled by snprintf.
inline void TDes16::DoFormat(TInt aOffset, const TDesC16& aFmt, va_list aArgs)
	{
	TInt pos = aOffset;
	const TText* f = aFmt.Ptr();
	TInt n = aFmt.Length();
	char conv[64];
	for (TInt i = 0; i < n; i++)
		{
		if (f[i] != (TText)'%')
			{
			Append(f[i]);
			pos++;
			continue;
			}
		// collect conversion spec
		TInt ci = 0;
		conv[ci++] = '%';
		i++;
		while (i < n && (f[i] == (TText)'-' || f[i] == (TText)'+' ||
			f[i] == (TText)' ' || f[i] == (TText)'#' || f[i] == (TText)'0'))
			conv[ci++] = (char)f[i++];
		while (i < n && f[i] >= (TText)'0' && f[i] <= (TText)'9')
			conv[ci++] = (char)f[i++];
		if (i < n && f[i] == (TText)'.')
			{
			conv[ci++] = '.'; i++;
			while (i < n && f[i] >= (TText)'0' && f[i] <= (TText)'9')
				conv[ci++] = (char)f[i++];
			}
		if (i >= n)
			break;
		TText spec = f[i];
		if (spec == (TText)'%')
			{
			Append((TText)'%');
			pos++;
			continue;
			}
		char out[64];
		switch ((char)spec)
			{
			case 'd': case 'i':
				conv[ci++] = 'd'; conv[ci] = 0;
				snprintf(out, sizeof(out), conv, va_arg(aArgs, int));
				break;
			case 'u':
				conv[ci++] = 'u'; conv[ci] = 0;
				snprintf(out, sizeof(out), conv, va_arg(aArgs, unsigned));
				break;
			case 'o':
				conv[ci++] = 'o'; conv[ci] = 0;
				snprintf(out, sizeof(out), conv, va_arg(aArgs, unsigned));
				break;
			case 'x': case 'X':
				conv[ci++] = (char)spec; conv[ci] = 0;
				snprintf(out, sizeof(out), conv, va_arg(aArgs, unsigned));
				break;
			case 'c':
				conv[ci++] = 'c'; conv[ci] = 0;
				snprintf(out, sizeof(out), conv, va_arg(aArgs, int));
				break;
			case 'S':
				{
				const TDesC16* des = va_arg(aArgs, const TDesC16*);
				if (des)
					Append(*des);
				out[0] = 0;
				break;
				}
			case 's':
				{
				const char* s = va_arg(aArgs, const char*);
				if (s)
					Copy8Append(s);
				out[0] = 0;
				break;
				}
			default:
				out[0] = 0;
				break;
			}
		if (out[0])
			Copy8Append(out);
		}
	}

inline void TDes16::Format(const TDesC16& aFmt, ...)
	{
	va_list args;
	va_start(args, aFmt);
	DoFormat(0, aFmt, args);
	va_end(args);
	}

inline void TDes16::AppendFormat(const TDesC16& aFmt, ...)
	{
	va_list args;
	va_start(args, aFmt);
	DoFormat(iLength, aFmt, args);
	va_end(args);
	}

// HBufC factories
inline HBufC8* HBufC8::NewL(TInt aLength)
	{
	HBufC8* p = new (ELeave) HBufC8(aLength);
	return p;
	}
inline HBufC8* HBufC8::NewLC(TInt aLength)
	{
	// CleanupStack is declared in e32base.h; NewLC defined out-of-line there.
	HBufC8* p = NewL(aLength);
	::ShimCleanupPushL(p);
	return p;
	}
inline HBufC8* HBufC8::NewMaxL(TInt aLength) { return NewL(aLength); }
inline HBufC8* HBufC8::NewMaxLC(TInt aLength) { return NewLC(aLength); }
inline HBufC8* HBufC8::AllocL() const
	{
	HBufC8* p = Alloc();
	if (!p)
		throw ::SymbianLeave(KErrNoMemory);
	return p;
	}
inline HBufC8* HBufC8::AllocLC() const
	{
	HBufC8* p = AllocL();
	::ShimCleanupPushL(p);
	return p;
	}
inline HBufC16* HBufC16::NewL(TInt aLength)
	{
	HBufC16* p = new (ELeave) HBufC16(aLength);
	return p;
	}
inline HBufC16* HBufC16::NewLC(TInt aLength)
	{
	HBufC16* p = NewL(aLength);
	::ShimCleanupPushL(p);
	return p;
	}

// Cleanup hook implemented in e32base.h
void ShimCleanupPushL(void* aPtr);

// TDesC8 Alloc family (defined after HBufC8)
inline HBufC8* TDesC8::Alloc() const
	{
	HBufC8* p = new (std::nothrow) HBufC8(iLength);
	if (p && iLength > 0)
		{
		memcpy(p->Des().Ptr(), iPtr, (size_t)iLength);
		p->SetLength(iLength);
		}
	return p;
	}
inline HBufC8* TDesC8::AllocL() const
	{
	HBufC8* p = Alloc();
	if (!p)
		throw ::SymbianLeave(KErrNoMemory);
	return p;
	}
inline HBufC8* TDesC8::AllocLC() const
	{
	HBufC8* p = AllocL();
	::ShimCleanupPushL(p);
	return p;
	}

// TDesC16 Alloc family (defined after HBufC16)
inline HBufC16* TDesC16::Alloc() const
	{
	HBufC16* p = new (std::nothrow) HBufC16(iLength);
	if (p && iLength > 0)
		{
		memcpy(p->Des().Ptr(), iPtr, (size_t)(iLength * 2));
		p->SetLength(iLength);
		}
	return p;
	}
inline HBufC16* TDesC16::AllocL() const
	{
	HBufC16* p = Alloc();
	if (!p)
		throw ::SymbianLeave(KErrNoMemory);
	return p;
	}
inline HBufC16* TDesC16::AllocLC() const
	{
	HBufC16* p = AllocL();
	::ShimCleanupPushL(p);
	return p;
	}

#endif // __E32STD_H_SHIM__
