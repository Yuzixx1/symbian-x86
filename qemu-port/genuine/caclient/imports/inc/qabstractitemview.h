/* qabstractitemview.h -- PORT SUBSTITUTE: only the ScrollHint enum the
 * genuine CaItemModel signal signature names; the view machinery itself is
 * an absent-widget-class. */
#ifndef __CACLIENT_SHIM_QABSTRACTITEMVIEW_H__
#define __CACLIENT_SHIM_QABSTRACTITEMVIEW_H__

class QAbstractItemView
    {
public:
    enum ScrollHint
        {
        EnsureVisible,
        EnsureItemVisible,
        PositionAtTop,
        PositionAtBottom,
        PositionAtCenter
        };
    };

#endif // __CACLIENT_SHIM_QABSTRACTITEMVIEW_H__
