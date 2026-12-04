/* qbytearray.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QBYTEARRAY_H__
#define __QT_SHIM_QBYTEARRAY_H__
#include <stub_any.h>
#include <qglobal.h>
class QByteArray : virtual public StubAny
    {
public:
    QByteArray() : iPtr(""), iLen(0) {}
    QByteArray(const char* aStr) : iPtr(aStr) { iLen = 0; if (aStr) while (aStr[iLen]) ++iLen; }
    const char* constData() const { return iPtr; }
    int length() const { return iLen; }
    bool isEmpty() const { return iLen == 0; }
private:
    const char* iPtr;
    int iLen;
    };
#endif
