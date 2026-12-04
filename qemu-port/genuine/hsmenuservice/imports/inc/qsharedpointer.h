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
    }
template<class T>
class QSharedPointer
    {
public:
    QSharedPointer() : iPtr(0) {}
    QSharedPointer(T* aPtr) : iPtr(aPtr) {}
    QSharedPointer(const QSharedPointer& aOther) : iPtr(aOther.iPtr) {}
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
private:
    T* iPtr;
    };
namespace QtSharedPointer
    {
    template<class T>
    class QWeakPointer
        {
        public:
        QWeakPointer() {}
        QWeakPointer(const QSharedPointer<T>&) {}
        T* data() const { return 0; }
        bool isNull() const { return true; }
        };
    }
using QtSharedPointer::QWeakPointer;
#endif
