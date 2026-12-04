/* qlist.h -- PORT SUBSTITUTE for the Qt list container.  Fixed-capacity
 * inline storage (the build's usages are drive lists and plugin path
 * lists); append past capacity is dropped (fail-closed). */
#ifndef __QT_SHIM_QLIST_H__
#define __QT_SHIM_QLIST_H__
#include <stub_any.h>

#include <qglobal.h>

template<class T>
class QList : public StubAny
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
    int size() const { return iCount; }
    bool isEmpty() const { return iCount == 0; }
    bool contains(const T& aValue) const
        { for (int i = 0; i < iCount; ++i)
              if (iElems[i] == aValue) return true;
          return false; }
    void clear() { iCount = 0; }
    const T& at(int aIndex) const { return iElems[aIndex]; }
    T& first() { return iElems[0]; }
    const T& first() const { return iElems[0]; }
    T& last() { return iElems[iCount - 1]; }
    T& operator[](int aIndex) { return iElems[aIndex]; }
    const T& operator[](int aIndex) const { return iElems[aIndex]; }
    T value(int aIndex) const { return iElems[aIndex]; }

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
