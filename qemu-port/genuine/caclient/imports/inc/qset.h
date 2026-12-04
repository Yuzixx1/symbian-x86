/* qset.h -- PORT SUBSTITUTE for the Qt set container.  Fixed-capacity
 * sorted array; duplicates ignored, insert past capacity dropped. */
#ifndef __CACLIENT_SHIM_QSET_H__
#define __CACLIENT_SHIM_QSET_H__
#include <qglobal.h>
#include <qlist.h>

template<class T>
class QSet
    {
public:
    enum { Capacity = 32 };
    QSet() : iCount(0) {}
    QSet(const QSet& aOther) { assign(aOther); }
    QSet& operator=(const QSet& aOther) { assign(aOther); return *this; }
    void insert(const T& aValue)
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iVals[i] < aValue) && !(aValue < iVals[i])) return;
        if (iCount >= Capacity) return;
        int p = iCount;
        while (p > 0 && iVals[p - 1] > aValue)
            { iVals[p] = iVals[p - 1]; --p; }
        iVals[p] = aValue;
        ++iCount;
        }
    bool contains(const T& aValue) const
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iVals[i] < aValue) && !(aValue < iVals[i])) return true;
        return false;
        }
    bool remove(const T& aValue)
        {
        for (int i = 0; i < iCount; ++i)
            if (!(iVals[i] < aValue) && !(aValue < iVals[i]))
                {
                for (int j = i; j + 1 < iCount; ++j) iVals[j] = iVals[j + 1];
                --iCount;
                return true;
                }
        return false;
        }
    QList<T> toList() const
        {
        QList<T> r;
        for (int i = 0; i < iCount; ++i) r.append(iVals[i]);
        return r;
        }
    QSet& unite(const QSet& aOther)
        {
        for (int i = 0; i < aOther.iCount; ++i) insert(aOther.iVals[i]);
        return *this;
        }
    int count() const { return iCount; }
    int size() const { return iCount; }
    bool isEmpty() const { return iCount == 0; }
    void clear() { iCount = 0; }
private:
    void assign(const QSet& aOther)
        {
        iCount = aOther.iCount < Capacity ? aOther.iCount : Capacity;
        for (int i = 0; i < iCount; ++i) iVals[i] = aOther.iVals[i];
        }
    T iVals[Capacity];
    int iCount;
    };

#endif // __CACLIENT_SHIM_QSET_H__
