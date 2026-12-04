/* qmobilityglobal.h -- PORT SUBSTITUTE for the Qt Mobility namespace
 * macros.  QTM_USE_NAMESPACE expands to plain `using namespace QtMobility;`
 * here (real Mobility collapses namespaces on some builds; either way only
 * the names must match for the genuine def ordinals to bind). */
#ifndef __QT_SHIM_QMOBILITYGLOBAL_H__
#define __QT_SHIM_QMOBILITYGLOBAL_H__
#define QTM_BEGIN_NAMESPACE namespace QtMobility {
#define QTM_END_NAMESPACE }
#define QTM_USE_NAMESPACE using namespace QtMobility;
#endif
