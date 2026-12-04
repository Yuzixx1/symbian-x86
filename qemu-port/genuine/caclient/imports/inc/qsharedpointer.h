/* qsharedpointer.h -- PORT SUBSTITUTE for Qt's shared/weak pointers.  The
 * substitutes do no real reference counting (the build is single-shot);
 * the QtSharedPointer::ExternalRefCount friend name the genuine
 * caiconcache.h spells is provided empty. */
#ifndef __CACLIENT_SHIM_QSHAREDPOINTER_H__
#define __CACLIENT_SHIM_QSHAREDPOINTER_H__
#include <qglobal.h>

namespace QtSharedPointer
    {
template<class T>
class ExternalRefCount
    {
public:
    ExternalRefCount() {}
    };
    }

template<class T> class QWeakPointer;

template<class T>
class QSharedPointer
    {
public:
    QSharedPointer() : iPtr(0) {}
    explicit QSharedPointer(T* aPtr) : iPtr(aPtr) {}
    QSharedPointer(const QSharedPointer& aOther) : iPtr(aOther.iPtr) {}
    template<class X> QSharedPointer(const QSharedPointer<X>& aOther)
        : iPtr(aOther.data()) {}
    template<class X> QSharedPointer(const QWeakPointer<X>& aOther)
        : iPtr(aOther.data()) {}
    QSharedPointer& operator=(const QSharedPointer& aOther)
        { iPtr = aOther.iPtr; return *this; }
    T* data() const { return iPtr; }
    T* operator->() const { return iPtr; }
    T& operator*() const { return *iPtr; }
    operator bool() const { return iPtr != 0; }
    bool operator!() const { return iPtr == 0; }
    bool isNull() const { return iPtr == 0; }
    void clear() { iPtr = 0; }
    QWeakPointer<T> toWeakRef() const { return QWeakPointer<T>(iPtr); }
private:
    T* iPtr;
    };

template<class T>
class QWeakPointer
    {
public:
    QWeakPointer() : iPtr(0) {}
    QWeakPointer(T* aPtr) : iPtr(aPtr) {}
    template<class X> QWeakPointer(const QWeakPointer<X>& aOther)
        : iPtr(aOther.data()) {}
    template<class X> QWeakPointer(const QSharedPointer<X>& aOther)
        : iPtr(aOther.data()) {}
    QWeakPointer& operator=(const QWeakPointer& aOther)
        { iPtr = aOther.iPtr; return *this; }
    T* data() const { return iPtr; }
    T* data() { return iPtr; }
    operator bool() const { return iPtr != 0; }
    bool operator!() const { return iPtr == 0; }
    bool isNull() const { return iPtr == 0; }
    QSharedPointer<T> toStrongRef() const { return QSharedPointer<T>(iPtr); }
private:
    T* iPtr;
    };

#endif // __CACLIENT_SHIM_QSHAREDPOINTER_H__
