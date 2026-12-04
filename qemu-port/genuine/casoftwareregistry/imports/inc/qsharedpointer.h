/* qsharedpointer.h -- PORT SUBSTITUTE.  Pointer-sized (the genuine
 * QSharedPointer<T> is one d-pointer wide): CaService::instance() and
 * getEntry()/createEntry() are genuine caclient imports that fill the
 * caller's return slot, so the size must match.  Destruction does nothing
 * (no refcount machinery is fabricated). */
#ifndef __QT_SHIM_QSHAREDPOINTER_H__
#define __QT_SHIM_QSHAREDPOINTER_H__
#include <qglobal.h>
namespace QtSharedPointer
    {
    template<class T> class ExternalRefCount;
    template<class T> class QWeakPointer;
    }
template<class T>
class QSharedPointer
    {
public:
    QSharedPointer() : iPtr(0) {}
    QSharedPointer(T* aPtr) : iPtr(aPtr) {}
    QSharedPointer(const QSharedPointer& aOther) : iPtr(aOther.iPtr) {}
    QSharedPointer(const QtSharedPointer::QWeakPointer<T>& aWeak)
        : iPtr(aWeak.iPtr) {}
    QSharedPointer& operator=(const QSharedPointer& aOther)
        { iPtr = aOther.iPtr; return *this; }
    ~QSharedPointer() {}
    T* operator->() const { return iPtr; }
    T& operator*() const { return *iPtr; }
    T* data() const { return iPtr; }
    T* get() const { return iPtr; }
    bool isNull() const { return iPtr == 0; }
    operator bool() const { return iPtr != 0; }
    bool operator!() const { return iPtr == 0; }
    void clear() { iPtr = 0; }
    QtSharedPointer::QWeakPointer<T> toWeakRef() const
        { return QtSharedPointer::QWeakPointer<T>(*this); }
private:
    T* iPtr;
    };
namespace QtSharedPointer
    {
    template<class T>
    class QWeakPointer
        {
        public:
        QWeakPointer() : iPtr(0) {}
        QWeakPointer(const QSharedPointer<T>& aPtr) : iPtr(aPtr.data()) {}
        template<class X> QWeakPointer(const QWeakPointer<X>& aOther)
            : iPtr(aOther.iPtr) {}
        T* data() const { return iPtr; }
        bool isNull() const { return iPtr == 0; }
        private:
        template<class X> friend class QWeakPointer;
        friend class ::QSharedPointer<T>;
        T* iPtr;
        };
    }
using QtSharedPointer::QWeakPointer;
#endif
