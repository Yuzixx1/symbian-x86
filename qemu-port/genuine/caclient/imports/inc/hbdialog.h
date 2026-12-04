/* hbdialog.h -- PORT SUBSTITUTE for the Orbit dialog base. */
#ifndef __QT_SHIM_HBDIALOG_H__
#define __QT_SHIM_HBDIALOG_H__
#include <qglobal.h>
#include <hbwidget.h>
class HbDialog : public HbWidget
    {
public:
    HbDialog(QGraphicsItem* aParent = 0) : HbWidget(aParent) {}
    };
#endif
