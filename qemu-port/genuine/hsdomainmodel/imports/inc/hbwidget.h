/* hbwidget.h -- PORT SUBSTITUTE for the Orbit widget base. */
#ifndef __QT_SHIM_HBWIDGET_H__
#define __QT_SHIM_HBWIDGET_H__
#include <qglobal.h>
#include <qgraphics.h>
class HbWidget : public QGraphicsWidget
    {
public:
    HbWidget(QGraphicsItem* aParent = 0) : QGraphicsWidget(aParent) {}
    };
#endif
