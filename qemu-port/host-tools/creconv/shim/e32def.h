// Host shim for Symbian e32def.h — minimal subset needed by the genuine
// centralrepository host-conversion sources (creconv).
// Semantics follow kernelhwsrv/kernel/eka/include/e32def.h where it matters.
#ifndef __E32DEF_H_SHIM__
#define __E32DEF_H_SHIM__

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <new>

typedef int8_t   TInt8;
typedef int16_t  TInt16;
typedef int32_t  TInt32;
typedef int64_t  TInt64;
typedef uint8_t  TUint8;
typedef uint16_t TUint16;
typedef uint32_t TUint32;
typedef uint64_t  TUint64;

typedef int      TInt;
typedef unsigned int TUint;
typedef bool     TBool;
typedef void     TAny;

typedef double   TReal;      // genuine TReal is a 64-bit IEEE double
typedef float   TReal32;
typedef double   TReal64;
typedef uint16_t TText;     // EPOC text is 16-bit
typedef uint16_t TText16;

const TBool ETrue  = true;
const TBool EFalse = false;

const TInt  KMaxTInt  = 0x7fffffff;
const TInt  KMinTInt  = (-KMaxTInt - 1);
const TUint KMaxTUint = 0xffffffffu;

// System-wide error codes (genuine e32def.h values — subset used by the
// centralrepository conversion sources)
const TInt KErrNone         = 0;
const TInt KErrNotFound     = -1;
const TInt KErrGeneral      = -2;
const TInt KErrCancel       = -3;
const TInt KErrNoMemory     = -4;
const TInt KErrNotSupported = -5;
const TInt KErrArgument     = -6;
const TInt KErrOverflow     = -9;
const TInt KErrAlreadyExists= -11;
const TInt KErrPathNotFound = -12;
const TInt KErrLocked       = -20;
const TInt KErrCorrupt      = -25;
const TInt KErrBadHandle    = -8;
const TInt KErrDied         = -30;
const TInt KErrInUse        = -11;
const TInt KErrServerBusy   = -26;
const TInt KErrNoSecureKeyboard = -28;
const TInt KErrBadDescriptor= -64;
const TInt KErrEof          = -87;
const TInt KErrNotReady     = -14;
const TInt KErrAccessDenied = -18;
const TInt KErrTerminated   = -31;
const TInt KErrDisconnected = -22;
const TInt KErrPermissionDenied = -46;

// ---- macros ----
#define GLREF_C extern
#define GLDEF_C
#define LOCAL_C static
#define IMPORT_C
#define EXPORT_C
#define _FOFF(c, m) ((TInt)(offsetof(c, m)))

// Leave machinery: a leave is a thrown SymbianLeave carrying a TInt reason.
class User;
struct SymbianLeave { TInt iReason; inline explicit SymbianLeave(TInt aReason) : iReason(aReason) {} };

#define TRAP(_r, _s) { TInt _leaveReason = KErrNone; try { _s; } catch (const ::SymbianLeave& _le) { _leaveReason = _le.iReason; } _r = _leaveReason; }
#define TRAPD(_r, _s) TInt _r; TRAP(_r, _s)

// ELeave placement argument for new(ELeave): leaves KErrNoMemory on failure.
class TELeave { };
#define ELeave (::TELeave())

inline void* operator new(size_t aSize, const TELeave&) throw (std::bad_alloc)
	{
	void* p = ::operator new(aSize, std::nothrow);
	if (!p)
		throw ::SymbianLeave(-4); // KErrNoMemory
	return p;
	}
inline void* operator new[](size_t aSize, const TELeave&) throw (std::bad_alloc)
	{
	void* p = ::operator new[](aSize, std::nothrow);
	if (!p)
		throw ::SymbianLeave(-4);
	return p;
	}
inline void  operator delete(void* aPtr, const TELeave&) throw () { ::operator delete(aPtr); }
inline void  operator delete[](void* aPtr, const TELeave&) throw () { ::operator delete[](aPtr); }

// ASSERT (genuine: panics in debug builds; host shim: assert)
#ifdef NDEBUG
#define ASSERT(x) ((void)0)
#else
#define ASSERT(x) ((x) ? (void)0 : (fprintf(stderr, "ASSERT failed: %s (%s:%d)\n", #x, __FILE__, __LINE__), abort()))
#endif
#define __ASSERT_ALWAYS(x, p) ASSERT(x)
#define __ASSERT_DEBUG(x, p) ASSERT(x)

// TUid / TUidType (genuine e32uid.h semantics: binary compare of iUid)
class TUid
	{
public:
	TUint32 iUid;
	inline TBool operator==(const TUid& aUid) const { return iUid == aUid.iUid; }
	inline TBool operator!=(const TUid& aUid) const { return iUid != aUid.iUid; }
	inline static TUid Uid(TInt aUid) { TUid u; u.iUid = (TUint32)aUid; return u; }
	inline static TUid Null() { TUid u; u.iUid = 0; return u; }
	};

class TUidType
	{
public:
	inline TUidType() { iUid1 = TUid::Null(); iUid2 = TUid::Null(); iUid3 = TUid::Null(); }
	inline TUidType(TUid aUid1) { iUid1 = aUid1; iUid2 = TUid::Null(); iUid3 = TUid::Null(); }
	inline TUidType(TUid aUid1, TUid aUid2) { iUid1 = aUid1; iUid2 = aUid2; iUid3 = TUid::Null(); }
	inline TUidType(TUid aUid1, TUid aUid2, TUid aUid3) { iUid1 = aUid1; iUid2 = aUid2; iUid3 = aUid3; }
	inline TUid operator[](TInt anIndex) const
		{
		switch (anIndex)
			{
		case 0: return iUid1;
		case 1: return iUid2;
		case 2: return iUid3;
		default: return TUid::Null();
			}
		}
	inline TUid MostDerived() const { return iUid3; }
private:
	TUid iUid1, iUid2, iUid3;
	};

const TUid KNullUid = { 0 };

// Types referenced by the genuine headers
class RMessage2 { public: RMessage2() {} };
class TRequestStatus { public: TRequestStatus() : iStatus(KErrNone) {} TInt Int() const { return iStatus; } TInt iStatus; };

template <class T>
class TPckgBuf
	{
public:
	TPckgBuf() {}
	TPckgBuf(const T& aT) : iBuf(aT) {}
	inline T& operator()() { return iBuf; }
	inline const T& operator()() const { return iBuf; }
private:
	T iBuf;
	};

#endif // __E32DEF_H_SHIM__
