/* qpointer.h -- GENERATED fail-closed substitute (genuinely absent from this workspace). */
#ifndef __HS_STUB_QPOINTER_H__
#define __HS_STUB_QPOINTER_H__
#include <stub_any.h>
#include <stub_any.h>
template<class T> class QPointer {
public:
  QPointer() {}
  QPointer(T*) {}
  T* data() const { return 0; }
  T* operator->() const { return 0; }
  operator T*() const { return 0; }
};

#endif // __HS_STUB_QPOINTER_H__
