/* qpixmap.h -- PORT SUBSTITUTE: no framebuffer painter exists in this build;
 * construction succeeds and painting is a no-op (fail-closed). */
#ifndef __QT_SHIM_QPIXMAP_H__
#define __QT_SHIM_QPIXMAP_H__
#include <qglobal.h>
#include <qgeometry.h>
#include <qnamespace.h>
#include <qpaintdevice.h>
class QPixmap : public QPaintDevice
    {
public:
    QPixmap() : iW(0), iH(0) {}
    QPixmap(const QSize& aSize) : iW(aSize.iW), iH(aSize.iH) {}
    int width() const { return iW; }
    int height() const { return iH; }
    void fill(Qt::GlobalColor) {}
private:
    int iW;
    int iH;
    };
#endif
