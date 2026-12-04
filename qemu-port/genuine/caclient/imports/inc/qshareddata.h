/* qshareddata.h -- PORT SUBSTITUTE for Qt's shared-data base and the
 * copy-on-write pointer the genuine CaEntry/CaIconDescription d-pointers
 * use.  Reference counting is real (increment on copy, delete at zero);
 * the private objects live in the image's static arena (port_shims.cpp). */
#ifndef __CACLIENT_SHIM_QSHAREDDATA_H__
#define __CACLIENT_SHIM_QSHAREDDATA_H__

class QSharedData
    {
public:
    mutable int ref;
    QSharedData() : ref(0) {}
    QSharedData(const QSharedData&) : ref(0) {}
    };

template<class T>
class QSharedDataPointer
    {
public:
    QSharedDataPointer() : iPtr(0) {}
    explicit QSharedDataPointer(T* aPtr) : iPtr(aPtr) { if (iPtr) ++iPtr->ref; }
    QSharedDataPointer(const QSharedDataPointer& aOther)
        : iPtr(aOther.iPtr) { if (iPtr) ++iPtr->ref; }
    QSharedDataPointer& operator=(const QSharedDataPointer& aOther)
        {
        if (this != &aOther)
            {
            if (iPtr && --iPtr->ref == 0) delete iPtr;
            iPtr = aOther.iPtr;
            if (iPtr) ++iPtr->ref;
            }
        return *this;
        }
    ~QSharedDataPointer() { if (iPtr && --iPtr->ref == 0) delete iPtr; }
    T& operator*() { return *iPtr; }
    const T& operator*() const { return *iPtr; }
    T* operator->() { return iPtr; }
    const T* operator->() const { return iPtr; }
    T* data() { return iPtr; }
    const T* data() const { return iPtr; }
    const T* constData() const { return iPtr; }
    T* detach() { return iPtr; }
    operator bool() const { return iPtr != 0; }
    bool operator!() const { return iPtr == 0; }
private:
    T* iPtr;
    };

#endif // __CACLIENT_SHIM_QSHAREDDATA_H__
