/* qsharedpointer.h -- GENERATED fail-closed substitute (genuinely absent from this workspace). */
#ifndef __HS_STUB_QSHAREDPOINTER_H__
#define __HS_STUB_QSHAREDPOINTER_H__
#include <stub_any.h>
#include <stub_any.h>
template<class T> class QSharedPointer {
public:
  QSharedPointer() {}  QSharedPointer(T*) {}
  T* operator->() const { return 0; }
  operator T*() const { return 0; }
};

#endif // __HS_STUB_QSHAREDPOINTER_H__
