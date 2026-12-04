/* qmap.h -- PORT SUBSTITUTE for the Qt sorted associative container.
 * Fixed-capacity sorted array; inserting past capacity fails closed
 * (returns without inserting).  The genuine CaEntry/CaQuery attribute
 * maps are the users. */
#ifndef __CACLIENT_SHIM_QMAP_H__
#define __CACLIENT_SHIM_QMAP_H__
#include <qglobal.h>
#include <qlist.h>
#include <qpair.h>

template<class K, class V>
class QMap
    {
public:
    enum { Capacity = 64 };
    typedef QPair<K, V> ValueType;
    QMap() : iCount(0) {}

    /* Qt-shaped iterator: operator-> reaches the mapped value (it->data()). */
    struct iterator
        {
        QPair<K, V>* iPair;
        iterator() : iPair(0) {}
        explicit iterator(QPair<K, V>* aPair) : iPair(aPair) {}
        V* operator->() const { return &iPair->second; }
        V& operator*() const { return iPair->second; }
        const K& key() const { return iPair->first; }
        V& value() const { return iPair->second; }
        bool operator==(const iterator& aOther) const
            { return iPair == aOther.iPair; }
        bool operator!=(const iterator& aOther) const
            { return iPair != aOther.iPair; }
        iterator& operator++() { ++iPair; return *this; }
        };
    iterator begin() { return iterator(iPairs); }
    iterator end() { return iterator(iPairs + iCount); }
    iterator find(const K& aKey)
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                return iterator(&iPairs[i]);
        return end();
        }
    QMap(const QMap& aOther) { assign(aOther); }
    QMap& operator=(const QMap& aOther) { assign(aOther); return *this; }

    void insert(const K& aKey, const V& aValue)
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                { iPairs[i].second = aValue; return; }
        if (iCount >= Capacity) return;
        int p = iCount;
        while (p > 0 && iPairs[p - 1].first > aKey)
            { iPairs[p] = iPairs[p - 1]; --p; }
        iPairs[p].first = aKey;
        iPairs[p].second = aValue;
        ++iCount;
        }
    V value(const K& aKey) const
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                return iPairs[i].second;
        return V();
        }
    V value(const K& aKey, const V& aDefault) const
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                return iPairs[i].second;
        return aDefault;
        }
    bool contains(const K& aKey) const
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                return true;
        return false;
        }
    bool remove(const K& aKey)
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                {
                for (int j = i; j + 1 < iCount; ++j)
                    iPairs[j] = iPairs[j + 1];
                --iCount;
                return true;
                }
        return false;
        }
    QList<K> keys() const
        {
        QList<K> r;
        for (int i = 0; i < iCount; ++i) r.append(iPairs[i].first);
        return r;
        }
    QList<V> values() const
        {
        QList<V> r;
        for (int i = 0; i < iCount; ++i) r.append(iPairs[i].second);
        return r;
        }
    int count() const { return iCount; }
    int size() const { return iCount; }
    bool isEmpty() const { return iCount == 0; }
    void clear() { iCount = 0; }
    V& operator[](const K& aKey)
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iPairs[i].first < aKey) && !(aKey < iPairs[i].first))
                return iPairs[i].second;
        insert(aKey, V());
        return iPairs[iCount - 1].second;
        }
    const V& operator[](const K& aKey) const { return value(aKey); }
private:
    void assign(const QMap& aOther)
        {
        iCount = aOther.iCount < Capacity ? aOther.iCount : Capacity;
        for (int i = 0; i < iCount; ++i) iPairs[i] = aOther.iPairs[i];
        }
    QPair<K, V> iPairs[Capacity];
    int iCount;
    };

#endif // __CACLIENT_SHIM_QMAP_H__
