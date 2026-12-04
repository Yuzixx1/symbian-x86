/* qscopedpointer.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QSCOPEDPOINTER_H__
#define __QT_SHIM_QSCOPEDPOINTER_H__
#include <stub_any.h>
#include <qglobal.h>
template<class T>
class QScopedPointer : virtual public StubAny
    {
public:
    explicit QScopedPointer(T* aPtr = 0) : iPtr(aPtr) {}
    ~QScopedPointer() {}
    T& operator*() const { return *iPtr; }
    T* operator->() const { return iPtr; }
    T* data() const { return iPtr; }
    T* get() const { return iPtr; }
    T* take() { T* p = iPtr; iPtr = 0; return p; }
    operator bool() const { return iPtr != 0; }
    bool operator!() const { return iPtr == 0; }
    void reset(T* aPtr = 0) { iPtr = aPtr; }
private:
    QScopedPointer(const QScopedPointer&);
    QScopedPointer& operator=(const QScopedPointer&);
    T* iPtr;
    };
#endif
