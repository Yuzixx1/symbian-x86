/* qmultimap.h -- PORT SUBSTITUTE for the Qt multi-map.  Fixed-capacity
 * sorted array allowing duplicate keys; inserting past capacity fails
 * closed. */
#ifndef __CACLIENT_SHIM_QMULTIMAP_H__
#define __CACLIENT_SHIM_QMULTIMAP_H__
#include <qglobal.h>
#include <qlist.h>
#include <qpair.h>

template<class K, class V>
class QMultiMap
    {
public:
    enum { Capacity = 32 };
    typedef QPair<K, V> ValueType;
    QMultiMap() : iCount(0) {}
    QMultiMap(const QMultiMap& aOther) { assign(aOther); }
    QMultiMap& operator=(const QMultiMap& aOther) { assign(aOther); return *this; }
    void insert(const K& aKey, const V& aValue)
        {
        if (iCount >= Capacity) return;
        int p = iCount;
        while (p > 0 && iPairs[p - 1].first > aKey)
            { iPairs[p] = iPairs[p - 1]; --p; }
        iPairs[p].first = aKey;
        iPairs[p].second = aValue;
        ++iCount;
        }
    QList<V> values(const K& aKey) const
        {
        QList<V> r;
        for (int i = 0; i < iCount; ++i)
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                r.append(iPairs[i].second);
        return r;
        }
    QList<K> keys() const
        {
        QList<K> r;
        for (int i = 0; i < iCount; ++i) r.append(iPairs[i].first);
        return r;
        }
    int count() const { return iCount; }
    int size() const { return iCount; }
    bool isEmpty() const { return iCount == 0; }
    void clear() { iCount = 0; }
    int remove(const K& aKey)
        {
        int removed = 0;
        for (int i = 0; i < iCount; )
            {
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                {
                for (int j = i; j + 1 < iCount; ++j) iPairs[j] = iPairs[j + 1];
                --iCount;
                ++removed;
                }
            else ++i;
            }
        return removed;
        }
private:
    void assign(const QMultiMap& aOther)
        {
        iCount = aOther.iCount < Capacity ? aOther.iCount : Capacity;
        for (int i = 0; i < iCount; ++i) iPairs[i] = aOther.iPairs[i];
        }
    QPair<K, V> iPairs[Capacity];
    int iCount;
    };

#endif // __CACLIENT_SHIM_QMULTIMAP_H__
