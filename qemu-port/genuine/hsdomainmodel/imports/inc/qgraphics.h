/* qgraphics.h -- PORT SUBSTITUTE for QGraphicsItem/QGraphicsWidget/
 * QGraphicsView/QPainter stubs the Hb surface needs. */
#ifndef __QT_SHIM_QGRAPHICS_H__
#define __QT_SHIM_QGRAPHICS_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qobject.h>
#include <qgeometry.h>
#include <qnamespace.h>
class QPainter : virtual public StubAny
    {
public:
    enum RenderHint { SmoothPixmapTransform = 1, Antialiasing = 2 };
    void setRenderHint(RenderHint, bool = true) {}
    };
class QGraphicsItem : virtual public StubAny
    {
public:
    enum GraphicsItemFlag { ItemHasNoContents = 1, ItemClipsChildrenToShape = 8, ItemIsPanel = 16 };
    virtual ~QGraphicsItem() {}
    };
class QGraphicsWidget : public QObject, public QGraphicsItem
    {
public:
    QGraphicsWidget(QGraphicsItem* aParent = 0)
        : QObject(0), iItemParent(aParent) {}
    QGraphicsItem* parentItem() const { return iItemParent; }
    QRectF rect() const { return QRectF(); }
private:
    QGraphicsItem* iItemParent;
    };
class QGraphicsView : virtual public StubAny
    {
public:
    enum ViewportUpdateMode { FullViewportUpdate = 1 };
    virtual ~QGraphicsView() {}
    void setViewportUpdateMode(ViewportUpdateMode) {}
    void setRenderHint(QPainter::RenderHint, bool = true) {}
    };
#endif
