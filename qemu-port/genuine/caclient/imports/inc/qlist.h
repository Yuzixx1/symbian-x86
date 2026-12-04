/* qlist.h -- PORT SUBSTITUTE for the Qt list container.  Fixed-capacity
 * inline storage (the build's usages are drive lists and plugin path
 * lists); append past capacity is dropped (fail-closed). */
#ifndef __QT_SHIM_QLIST_H__
#define __QT_SHIM_QLIST_H__
#include <stub_any.h>

#include <qglobal.h>

template<class T>
class QList : virtual public StubAny
    {
public:
    enum { Capacity = 32 };
    typedef T Type;
    typedef T* iterator;
    typedef const T* const_iterator;

    QList() : iCount(0) {}
    QList(const QList& aList) { assign(aList); }
    QList& operator=(const QList& aList) { assign(aList); return *this; }

    void append(const T& aValue)
        { if (iCount < Capacity) iElems[iCount++] = aValue; }
    QList& operator<<(const T& aValue) { append(aValue); return *this; }
    void prepend(const T& aValue)
        { if (iCount < Capacity) { for (int i = iCount; i > 0; --i)
              iElems[i] = iElems[i - 1]; iElems[0] = aValue; ++iCount; } }
    void removeFirst() { if (iCount > 0) { for (int i = 1; i < iCount; ++i)
              iElems[i - 1] = iElems[i]; --iCount; } }

    int count() const { return iCount; }
    bool isEmpty() const { return iCount == 0; }
    T& first() { return iElems[0]; }
    const T& first() const { return iElems[0]; }
    T& last() { return iElems[iCount - 1]; }
    const T& last() const { return iCount ? iElems[iCount - 1] : iElems[0]; }
    T& operator[](int aIndex) { return iElems[aIndex]; }
    const T& operator[](int aIndex) const { return iElems[aIndex]; }
    T value(int aIndex) const { return iElems[aIndex]; }
    const T& at(int aIndex) const { return iElems[aIndex]; }
    void insert(int aIndex, const T& aValue)
        {
        if (aIndex < 0 || aIndex > iCount || iCount >= Capacity) return;
        for (int i = iCount; i > aIndex; --i) iElems[i] = iElems[i - 1];
        iElems[aIndex] = aValue;
        ++iCount;
        }
    void removeAt(int aIndex)
        {
        if (aIndex < 0 || aIndex >= iCount) return;
        for (int i = aIndex; i + 1 < iCount; ++i)
            iElems[i] = iElems[i + 1];
        --iCount;
        }
    bool removeOne(const T& aValue)
        {
        for (int i = 0; i < iCount; ++i)
            if (iElems[i] == aValue)
                { removeAt(i); return true; }
        return false;
        }
    void remove(const T& aValue) { removeOne(aValue); }
    T takeFirst()
        { T v = iCount ? iElems[0] : T();
          if (iCount) removeAt(0);
          return v; }
    T takeAt(int aIndex)
        {
        T v = (aIndex >= 0 && aIndex < iCount) ? iElems[aIndex] : T();
        removeAt(aIndex);
        return v;
        }
    int indexOf(const T& aValue, int aFrom = 0) const
        {
        for (int i = aFrom; i < iCount; ++i)
            if (iElems[i] == aValue) return i;
        return -1;
        }
    bool contains(const T& aValue) const
        { return indexOf(aValue) >= 0; }
    int size() const { return iCount; }
    void clear() { iCount = 0; }

    iterator begin() { return iElems; }
    iterator end() { return iElems + iCount; }
    const_iterator begin() const { return iElems; }
    const_iterator end() const { return iElems + iCount; }
private:
    void assign(const QList& aList)
        { iCount = aList.iCount < Capacity ? aList.iCount : Capacity;
          for (int i = 0; i < iCount; ++i) iElems[i] = aList.iElems[i]; }
    T iElems[Capacity];
    int iCount;
    };

template<class Container>
inline bool qListContains(const Container&, const typename Container::Type&)
    { return false; }

#endif // __QT_SHIM_QLIST_H__
