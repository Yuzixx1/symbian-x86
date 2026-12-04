/* qhash.h -- PORT SUBSTITUTE for the Qt hash container.  Only the
 * const-lookup surface the unmodified sources exercise is declared;
 * there is no real storage (fail-closed: lookups return default values). */
#ifndef __QT_SHIM_QHASH_H__
#define __QT_SHIM_QHASH_H__
#include <stub_any.h>

#include <qglobal.h>

template<class K, class V>
class QHash : public StubAny
    {
public:
    enum { Capacity = 32 };
    typedef K Key;
    typedef V Type;
    V operator[](const K& aKey) const { return value(aKey); }
    V value(const K& aKey) const
        { for (int i = 0; i < iCount; ++i)
              if (iKeys[i] == aKey) return iVals[i];
          return V(); }
    V& operator[](const K& aKey)
        { for (int i = 0; i < iCount; ++i)
              if (iKeys[i] == aKey) return iVals[i];
          if (iCount < Capacity)
              { iKeys[iCount] = aKey; return iVals[iCount++]; }
          static V sOverflow;
          return sOverflow; }
    bool contains(const K& aKey) const
        { for (int i = 0; i < iCount; ++i)
              if (iKeys[i] == aKey) return true;
          return false; }
    bool isEmpty() const { return iCount == 0; }
    int count() const { return iCount; }
    void insert(const K& aKey, const V& aVal)
        { for (int i = 0; i < iCount; ++i)
              if (iKeys[i] == aKey) { iVals[i] = aVal; return; }
          if (iCount < Capacity)
              { iKeys[iCount] = aKey; iVals[iCount++] = aVal; } }
    void clear() { iCount = 0; }
private:
    K iKeys[Capacity];
    V iVals[Capacity];
    int iCount;
    };

template<class K, class V>
class QMultiMap : public StubAny
    {
public:
    typedef K Key;
    typedef V Type;
    };

#endif // __QT_SHIM_QHASH_H__
