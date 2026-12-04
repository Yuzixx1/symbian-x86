/* qabstractitemview.h -- PORT SUBSTITUTE: the genuine caitemmodel.h uses
 * QAbstractItemView::ScrollHint only as a signal argument type. */
#ifndef __QT_SHIM_QABSTRACTITEMVIEW_H__
#define __QT_SHIM_QABSTRACTITEMVIEW_H__
#include <qglobal.h>
class QAbstractItemView
    {
public:
    enum ScrollHint
        {
        EnsureVisible = 0,
        PositionAtTop = 1,
        PositionAtBottom = 2,
        PositionAtCenter = 3
        };
    virtual ~QAbstractItemView() {}
    };
#endif
