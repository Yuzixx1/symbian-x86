/* hbfeedback.h -- PORT SUBSTITUTE (HbFeedback class is NOT in this
 * workspace); only the InstantEffect enum surface the genuine
 * hsconfiguration.h getters/setters use is declared. */
#ifndef __QT_SHIM_HBFEEDBACK_H__
#define __QT_SHIM_HBFEEDBACK_H__
#include <qglobal.h>
namespace HbFeedback
    {
    enum InstantEffect
        {
        InstantEffect_None = 0,
        InstantEffect_Basic = 1,
        InstantEffect_Sensitive = 2,
        Sensitive = 2, ItemPick = 3, ItemDrop = 4, BounceEffect = 5, ItemMoveOver = 6, BasicItem = 7
        };
    }
#endif
