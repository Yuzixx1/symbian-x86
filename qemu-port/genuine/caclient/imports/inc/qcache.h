/* qcache.h -- PORT SUBSTITUTE for the Qt cache.  Fixed-capacity, no
 * eviction policy beyond "newest wins"; the genuine CaIconCache is the
 * only user and its entries are icon handles. */
#ifndef __CACLIENT_SHIM_QCACHE_H__
#define __CACLIENT_SHIM_QCACHE_H__
#include <qglobal.h>
#include <qlist.h>

template<class K, class T>
class QCache
    {
public:
    enum { Capacity = 32 };
    QCache() : iCount(0) {}
    ~QCache() { clear(); }
    bool insert(const K& aKey, T* aObject, int aCost = 1)
        {
        if (!aObject) return false;
        for (int i = 0; i < iCount; ++i)
            if (iKeys[i] == aKey)
                { delete iObjects[i]; iKeys[i] = aKey;
                  iObjects[i] = aObject; return true; }
        if (iCount < Capacity)
            { iKeys[iCount] = aKey; iObjects[iCount] = aObject; ++iCount;
              return true; }
        delete aObject;
        return false;
        }
    T* object(const K& aKey) const
        {
        for (int i = 0; i < iCount; ++i)
            if (iKeys[i] == aKey) return iObjects[i];
        return 0;
        }
    T* operator[](const K& aKey) const { return object(aKey); }
    bool contains(const K& aKey) const { return object(aKey) != 0; }
    bool remove(const K& aKey)
        {
        for (int i = 0; i < iCount; ++i)
            if (iKeys[i] == aKey)
                {
                delete iObjects[i];
                for (int j = i; j + 1 < iCount; ++j)
                    { iKeys[j] = iKeys[j + 1]; iObjects[j] = iObjects[j + 1]; }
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
    void clear()
        {
        for (int i = 0; i < iCount; ++i) delete iObjects[i];
        iCount = 0;
        }
    int totalCost() const { return 0; }
    void setMaxCost(int) {}
private:
    K iKeys[Capacity];
    T* iObjects[Capacity];
    int iCount;
    };

#endif // __CACLIENT_SHIM_QCACHE_H__
