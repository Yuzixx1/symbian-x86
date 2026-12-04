/* hbmainwindow.h -- PORT SUBSTITUTE for the Orbit main window. */
#ifndef __QT_SHIM_HBMAINWINDOW_H__
#define __QT_SHIM_HBMAINWINDOW_H__
#include <qglobal.h>
#include <qgraphics.h>
class HbMainWindow : public QGraphicsView, public QGraphicsWidget
    {
public:
    HbMainWindow() : QGraphicsView(), QGraphicsWidget(0) {}
    };
#endif
