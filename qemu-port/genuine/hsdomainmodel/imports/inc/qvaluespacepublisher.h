/* qvaluespacepublisher.h -- PORT SUBSTITUTE for the Qt Mobility publish &
 * subscribe value space. */
#ifndef __QT_SHIM_QVALUESPACEPUBLISHER_H__
#define __QT_SHIM_QVALUESPACEPUBLISHER_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qmobilityglobal.h>
#include <qobject.h>
#include <qstring.h>
#include <qvariant.h>
class QValueSpace : virtual public StubAny
    {
public:
    enum LayerOptions
        {
        PermanentLayer = 1,
        volatileLayer = 2
        };
    };
QTM_BEGIN_NAMESPACE
class QValueSpacePublisher : virtual public StubAny
    {
public:
    QValueSpacePublisher(const QString&) {}
    QValueSpacePublisher(QValueSpace::LayerOptions, const QString&) {}
    bool isConnected() { return false; }
    void setValue(const QString&, const QVariant&) {}
    };
QTM_END_NAMESPACE
#endif
