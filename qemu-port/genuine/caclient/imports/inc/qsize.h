/* qsize.h -- PORT SUBSTITUTE for the Qt integer size class. */
#ifndef __CACLIENT_SHIM_QSIZE_H__
#define __CACLIENT_SHIM_QSIZE_H__
#include <qglobal.h>

class QSize
    {
public:
    QSize() : iW(-1), iH(-1) {}
    QSize(int aW, int aH) : iW(aW), iH(aH) {}
    int width() const { return iW; }
    int height() const { return iH; }
    void setWidth(int aW) { iW = aW; }
    void setHeight(int aH) { iH = aH; }
    bool isValid() const { return iW >= 0 && iH >= 0; }
    bool isEmpty() const { return iW < 1 || iH < 1; }
    bool isNull() const { return iW == 0 && iH == 0; }
    bool operator==(const QSize& aOther) const
        { return iW == aOther.iW && iH == aOther.iH; }
    bool operator!=(const QSize& aOther) const { return !(*this == aOther); }
private:
    int iW;
    int iH;
    };

#endif // __CACLIENT_SHIM_QSIZE_H__
