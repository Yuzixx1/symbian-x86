/* qshareddata.h -- PORT SUBSTITUTE.  Pointer-sized like the genuine
 * QSharedDataPointer<T> so the genuine CaEntry/CaIconDescription layouts
 * (QSharedDataPointer<XxxPrivate> m_d) keep their genuine width.  The
 * caclient side owns the real storage through its genuine imports. */
#ifndef __QT_SHIM_QSHAREDDATA_H__
#define __QT_SHIM_QSHAREDDATA_H__
#include <qglobal.h>
class QSharedData;
template<class T>
class QSharedDataPointer
    {
public:
    QSharedDataPointer(T* aPtr = 0) : iPtr(aPtr) {}
    QSharedDataPointer(const QSharedDataPointer& aOther) : iPtr(aOther.iPtr) {}
    QSharedDataPointer& operator=(const QSharedDataPointer& aOther)
        { iPtr = aOther.iPtr; return *this; }
    ~QSharedDataPointer() {}
    T* operator->() const { return iPtr; }
    T& operator*() const { return *iPtr; }
    T* data() const { return iPtr; }
    T* take() { T* p = iPtr; iPtr = 0; return p; }
    operator T*() const { return iPtr; }
private:
    T* iPtr;
    };
#endif
