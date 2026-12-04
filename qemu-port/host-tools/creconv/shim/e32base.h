// Host shim for Symbian e32base.h — minimal subset needed by the genuine
// centralrepository host-conversion sources (creconv).
// RArray/RPointerArray semantics follow kernelhwsrv/kernel/eka/include/e32cmn.h.
#ifndef __E32BASE_H_SHIM__
#define __E32BASE_H_SHIM__

#include <vector>
#include <cstdlib>
#include <new>

#include "e32std.h"

// ---------------------------------------------------------------------------
// CBase
class CBase
	{
public:
	inline CBase() {}
	virtual ~CBase() {}
	inline void Delete(CBase* aPtr) { delete aPtr; }
	};

// ---------------------------------------------------------------------------
// CleanupStack
typedef void (*TCleanupOperation)(void* aPtr);

class TCleanupItem
	{
public:
	inline TCleanupItem() : iOperation(0), iPtr(0) {}
	inline TCleanupItem(TCleanupOperation anOperation, TAny* aPtr)
		: iOperation(anOperation), iPtr(aPtr) {}
	TCleanupOperation iOperation;
	TAny* iPtr;
	};

class CleanupStack
	{
public:
	static void PushL(TCleanupItem anItem)
		{
		Stack().push_back(anItem);
		}
	static void PushL(TAny* aPtr)
		{
		PushL(TCleanupItem(&CleanupFreePtr, aPtr));
		}
	template <class T>
	static void PushL(T* aPtr)
		{
		PushL(TCleanupItem(&TypedDelete<T>, (TAny*)aPtr));
		}
	static void Pop()
		{
		Pop(1);
		}
	static void Pop(TInt aCount)
		{
		CheckCount(aCount);
		Stack().resize(Stack().size() - (size_t)aCount);
		}
	static void Pop(const void* anItem)
		{
		Pop(1, anItem);
		}
	static void Pop(TInt aCount, const void* anItem)
		{
		TInt n = Locate(aCount, anItem);
		Stack().resize(Stack().size() - (size_t)n);
		}
	static void PopAndDestroy()
		{
		PopAndDestroy(1);
		}
	static void PopAndDestroy(TInt aCount)
		{
		CheckCount(aCount);
		for (TInt i = 0; i < aCount; i++)
			{
			TCleanupItem item = Stack().back();
			Stack().pop_back();
			Invoke(item);
			}
		}
	static void PopAndDestroy(const void* anItem)
		{
		PopAndDestroy(1, anItem);
		}
	static void PopAndDestroy(TInt aCount, const void* anItem)
		{
		TInt n = Locate(aCount, anItem);
		for (TInt i = 0; i < n; i++)
			{
			TCleanupItem item = Stack().back();
			Stack().pop_back();
			Invoke(item);
			}
		}
private:
	static std::vector<TCleanupItem>& Stack()
		{
		static std::vector<TCleanupItem> stack;
		return stack;
		}
	static void Invoke(const TCleanupItem& anItem)
		{
		if (anItem.iOperation)
			(*anItem.iOperation)(anItem.iPtr);
		}
	static void CheckCount(TInt aCount)
		{
		if (aCount < 1 || (size_t)aCount > Stack().size())
			{
			fprintf(stderr, "CleanupStack: underflow\n");
			abort();
			}
		}
	// genuine Pop(count, anchor): pop up to and including the anchor
	static TInt Locate(TInt aCount, const void* anItem)
		{
		CheckCount(aCount);
		size_t size = Stack().size();
		for (TInt i = 0; i < aCount; i++)
			{
			if (Stack()[(size_t)(size - 1 - i)].iPtr == anItem)
				return i + 1;
			}
		fprintf(stderr, "CleanupStack: anchor not on stack\n");
		abort();
		return 0;
		}
	template <class T>
	static void TypedDelete(void* aPtr) { delete (T*)aPtr; }
	static void CleanupFreePtr(void* aPtr) { free(aPtr); }
	};

template <class T>
inline void CleanupClosePushL(T& anObject)
	{
	class TCloser
		{
	public:
		static void DoClose(void* aPtr) { static_cast<T*>(aPtr)->Close(); }
		};
	CleanupStack::PushL(TCleanupItem(&TCloser::DoClose, (TAny*)&anObject));
	}

template <class T>
inline void CleanupDeletePushL(T* anObject)
	{
	CleanupStack::PushL(anObject);
	}

inline void ShimCleanupPushL(void* aPtr) { CleanupStack::PushL(aPtr); }
inline void ShimCleanupPushL(const void* aPtr) { CleanupStack::PushL((TAny*)aPtr); }

// ---------------------------------------------------------------------------
// RArray<T> / RPointerArray<T>
const TInt KSegmentedGranularity = 8;
const TInt EDefaultGranularity = 16;

template <class T>
class RArray
	{
public:
	inline explicit RArray(TInt aGranularity = EDefaultGranularity)
		: iKeyOffset(0), iGranularity(aGranularity < 1 ? 1 : aGranularity) {}
	inline RArray(TInt aGranularity, TInt aKeyOffset)
		: iKeyOffset(aKeyOffset), iGranularity(aGranularity < 1 ? 1 : aGranularity) {}
	inline ~RArray() {}
	inline TInt Count() const { return (TInt)iV.size(); }
	inline const T& operator[](TInt anIndex) const { return iV[(size_t)anIndex]; }
	inline T& operator[](TInt anIndex) { return iV[(size_t)anIndex]; }
	void Close() { Reset(); }
	void Reset() { iV.clear(); iV.shrink_to_fit(); }
	TInt Append(const T& anEntry)
		{
		iV.push_back(anEntry);
		return KErrNone;
		}
	void AppendL(const T& anEntry)
		{
		if (Append(anEntry) != KErrNone)
			User::Leave(KErrNoMemory);
		}
	TInt Insert(const T& anEntry, TInt aPos)
		{
		iV.insert(iV.begin() + aPos, anEntry);
		return KErrNone;
		}
	void InsertL(const T& anEntry, TInt aPos)
		{
		if (Insert(anEntry, aPos) != KErrNone)
			User::Leave(KErrNoMemory);
		}
	void Remove(TInt anIndex)
		{
		if (anIndex >= 0 && anIndex < Count())
			iV.erase(iV.begin() + anIndex);
		}
	TInt Granularity() const { return iGranularity; }
	void Compress() {}
	// key-based: key is the TUint32 at iKeyOffset within each entry
	TUint32 KeyAt(const T& anEntry) const
		{
		return iKeyOffset
			? *(const TUint32*)((const char*)&anEntry + iKeyOffset)
			: *(const TUint32*)(const char*)&anEntry;
		}
	TInt FindInUnsignedKeyOrder(const T& anEntry, TInt& aIndex) const
		{
		// genuine: returns index of the first entry whose key >= anEntry's key,
		// or the insertion point; never KErrNotFound for this overload.
		TInt lo = 0, hi = Count();
		while (lo < hi)
			{
			TInt mid = (lo + hi) / 2;
			if (KeyAt(iV[(size_t)mid]) < KeyAt(anEntry))
				lo = mid + 1;
			else
				hi = mid;
			}
		aIndex = lo;
		return KErrNone;
		}
	TInt FindInUnsignedKeyOrder(const T& anEntry) const
		{
		TInt lo = 0, hi = Count() - 1;
		while (lo <= hi)
			{
			TInt mid = (lo + hi) / 2;
			TUint32 k = KeyAt(iV[(size_t)mid]);
			TUint32 kk = KeyAt(anEntry);
			if (k == kk) return mid;
			if (k < kk) lo = mid + 1; else hi = mid - 1;
			}
		return KErrNotFound;
		}
	TInt InsertInUnsignedKeyOrder(const T& anEntry)
		{
		TInt i = Count();
		while (i > 0 && KeyAt(iV[(size_t)(i - 1)]) > KeyAt(anEntry))
			i--;
		if (i < Count() && KeyAt(iV[(size_t)i]) == KeyAt(anEntry))
			return KErrAlreadyExists;
		if (Insert(anEntry, i) != KErrNone)
			return KErrNoMemory;
		return KErrNone;
		}
	TInt InsertInUnsignedKeyOrderL(const T& anEntry)
		{
		TInt r = InsertInUnsignedKeyOrder(anEntry);
		if (r != KErrNone)
			User::Leave(r);
		return KErrNone;
		}
	TInt InsertInOrder(const T& anEntry, const TLinearOrder<T>& anOrder)
		{
		TInt i = Count();
		while (i > 0 && anOrder(iV[(size_t)(i - 1)], anEntry) > 0)
			i--;
		if (Insert(anEntry, i) != KErrNone)
			return KErrNoMemory;
		return KErrNone;
		}
	TInt InsertInOrderL(const T& anEntry, const TLinearOrder<T>& anOrder)
		{
		TInt r = InsertInOrder(anEntry, anOrder);
		if (r != KErrNone)
			User::Leave(r);
		return KErrNone;
		}
	TInt Find(const T& anEntry, const TIdentityRelation<T>& anIdentity) const
		{
		for (TInt i = 0; i < Count(); i++)
			if (anIdentity(iV[(size_t)i], anEntry))
				return i;
		return KErrNotFound;
		}
protected:
	std::vector<T> iV;
	TInt iKeyOffset;
	TInt iGranularity;
	};

template <class T>
class RPointerArray
	{
public:
	inline explicit RPointerArray(TInt aGranularity = EDefaultGranularity)
		: iGranularity(aGranularity < 1 ? 1 : aGranularity) {}
	inline ~RPointerArray() {}
	inline TInt Count() const { return (TInt)iV.size(); }
	inline T* const& operator[](TInt anIndex) const { return reinterpret_cast<T* const&>(iV[(size_t)anIndex]); }
	inline T*& operator[](TInt anIndex) { return reinterpret_cast<T*&>(iV[(size_t)anIndex]); }
	void Close() { Reset(); }
	void Reset()
		{
		iV.clear();
		iV.shrink_to_fit();
		}
	void ResetAndDestroy()
		{
		for (size_t i = 0; i < iV.size(); i++)
			delete (T*)iV[i];
		iV.clear();
		iV.shrink_to_fit();
		}
	TInt Append(const T* anEntry)
		{
		iV.push_back((void*)anEntry);
		return KErrNone;
		}
	void AppendL(const T* anEntry)
		{
		if (Append(anEntry) != KErrNone)
			User::Leave(KErrNoMemory);
		}
	void Remove(TInt anIndex)
		{
		if (anIndex >= 0 && anIndex < Count())
			iV.erase(iV.begin() + anIndex);
		}
	TInt Insert(const T* anEntry, TInt aPos)
		{
		iV.insert(iV.begin() + aPos, (void*)anEntry);
		return KErrNone;
		}
	TInt Find(const T* anEntry, const TIdentityRelation<T>& anIdentity) const
		{
		for (TInt i = 0; i < Count(); i++)
		if (anIdentity(*(T*)iV[(size_t)i], *anEntry))
				return i;
		return KErrNotFound;
		}
	TInt Find(const T* anEntry) const
		{
		for (TInt i = 0; i < Count(); i++)
			if (*(T*)iV[(size_t)i] == *anEntry)
				return i;
		return KErrNotFound;
		}
	TInt InsertInOrder(const T* anEntry, const TLinearOrder<T>& anOrder)
		{
		TInt i = Count();
		while (i > 0 && anOrder(*(T*)iV[(size_t)(i - 1)], *anEntry) > 0)
			i--;
		if (Insert(anEntry, i) != KErrNone)
			return KErrNoMemory;
		return KErrNone;
		}
	TInt InsertInOrderL(const T* anEntry, const TLinearOrder<T>& anOrder)
		{
		TInt r = InsertInOrder(anEntry, anOrder);
		if (r != KErrNone)
			User::Leave(r);
		return KErrNone;
		}
protected:
	std::vector<void*> iV;
	TInt iGranularity;
	};

#endif // __E32BASE_H_SHIM__
