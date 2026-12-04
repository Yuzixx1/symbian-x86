/* qhash.h -- PORT SUBSTITUTE for the Qt hash container.  Fixed-capacity
 * linear-probed store (the build's usages are the CaItemModelList entry
 * cache and the attribute maps); insert past capacity fails closed. */
#ifndef __QT_SHIM_QHASH_H__
#define __QT_SHIM_QHASH_H__
#include <stub_any.h>

#include <qglobal.h>
#include <qlist.h>

template<class K, class V>
class QHash : virtual public StubAny
    {
public:
    enum { Capacity = 64 };
    typedef K Key;
    typedef V Type;
    QHash() : iCount(0) {}
    void insert(const K& aKey, const V& aValue)
        {
        for (int i = 0; i < iCount; ++i)
            if (iKeys[i] == aKey)
                { iVals[i] = aValue; return; }
        if (iCount >= Capacity) return;
        iKeys[iCount] = aKey;
        iVals[iCount] = aValue;
        ++iCount;
        }
    V value(const K& aKey) const
        {
        for (int i = 0; i < iCount; ++i)
            if (iKeys[i] == aKey) return iVals[i];
        return V();
        }
    V value(const K& aKey, const V& aDefault) const
        {
        for (int i = 0; i < iCount; ++i)
            if (iKeys[i] == aKey) return iVals[i];
        return aDefault;
        }
    V operator[](const K& aKey) const { return value(aKey); }
    bool contains(const K& aKey) const
        {
        for (int i = 0; i < iCount; ++i)
            if (iKeys[i] == aKey) return true;
        return false;
        }
    bool remove(const K& aKey)
        {
        for (int i = 0; i < iCount; ++i)
            if (iKeys[i] == aKey)
                {
                for (int j = i; j + 1 < iCount; ++j)
                    { iKeys[j] = iKeys[j + 1]; iVals[j] = iVals[j + 1]; }
                --iCount;
                return true;
                }
        return false;
        }
    QList<K> keys() const
        {
        QList<K> r;
        for (int i = 0; i < iCount; ++i) r.append(iKeys[i]);
        return r;
        }
    int count() const { return iCount; }
    int size() const { return iCount; }
    bool isEmpty() const { return iCount == 0; }
    void clear() { iCount = 0; }
private:
    K iKeys[Capacity];
    V iVals[Capacity];
    int iCount;
    };

#endif // __QT_SHIM_QHASH_H__
