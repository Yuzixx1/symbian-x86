/* qnamespace.h -- PORT SUBSTITUTE for the Qt namespace header. */
#ifndef __QT_SHIM_QNAMESPACE_H__
#define __QT_SHIM_QNAMESPACE_H__

#include <qglobal.h>

namespace Qt
    {
    enum ConnectionType
        {
        AutoConnection = 0,
        QueuedConnection = 2
        };
    enum Key
        {
        Key_Escape = 0x01000000,
        Key_Home = 0x01000010,
        Key_No = 0x1000000 + 0x0057   // distinct placeholder; no Qt runtime
        };
    enum Orientation
        {
        Vertical = 0,
        Horizontal = 1
        };
    enum ItemSelectionMode
        {
        IntersectsItemShape = 1
        };
    enum ItemDataRole
        {
        DisplayRole = 0, DecorationRole = 1, EditRole = 2,
        ToolTipRole = 3, StatusTipRole = 4, WhatsThisRole = 5,
        UserRole = 0x0100
        };
    enum AlignmentFlag
        {
        AlignLeft = 1, AlignRight = 2, AlignHCenter = 4,
        AlignTop = 32, AlignBottom = 64, AlignVCenter = 128,
        AlignCenter = AlignHCenter | AlignVCenter
        };
    enum GlobalColor
        {
        black, white, red, green, blue, cyan, magenta, yellow,
        gray, lightGray, darkGray, darkCyan, transparent
        };
    enum AspectRatioMode { IgnoreAspectRatio = 0, KeepAspectRatio = 1,
                           KeepAspectRatioByExpanding = 2 };
    enum WidgetAttribute { WA_DeleteOnClose = 1, WA_TranslucentBackground = 2 };
    enum SortOrder { AscendingOrder = 0, DescendingOrder = 1 };
    enum CaseSensitivity { CaseSensitive = 0, CaseInsensitive = 1 };
    typedef QFlags<AlignmentFlag> Alignment;
    enum WindowType { Widget = 0, Window = 1, Dialog = 2 | Window };
    typedef QFlags<AlignmentFlag> Alignment;
    }

#endif // __QT_SHIM_QNAMESPACE_H__
