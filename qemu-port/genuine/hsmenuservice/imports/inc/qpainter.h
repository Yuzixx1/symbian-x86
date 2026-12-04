/* qpainter.h -- PORT SUBSTITUTE: painting is fail-closed (records nothing). */
#ifndef __QT_SHIM_QPAINTER_H__
#define __QT_SHIM_QPAINTER_H__
#include <qglobal.h>
#include <qgeometry.h>
#include <qpaintdevice.h>
#include <qnamespace.h>
class QPainter
    {
public:
    enum RenderHint { SmoothPixmapTransform = 1, Antialiasing = 2 };
    QPainter() {}
    ~QPainter() {}
    bool begin(QPaintDevice*) { return true; }
    bool end() { return true; }
    void setRenderHint(RenderHint, bool = true) {}
    };
#include <qpixmap.h>
#endif
