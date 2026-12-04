/* qservice.h -- PORT SUBSTITUTE for the Qt Mobility serviceframework
 * (genuinely absent: no sources, no headers, no eabi .def). */
#ifndef __CACLIENT_SHIM_QSERVICE_H__
#define __CACLIENT_SHIM_QSERVICE_H__
#include <qglobal.h>
#include <qstring.h>
#include <qlist.h>

QTM_BEGIN_NAMESPACE

class QServiceInterfaceDescriptor
    {
public:
    enum ServiceAction { CustomAction = 0 };
    QString interfaceName() const { return QString(); }
    QString functionName() const { return QString(); }
    QString serviceName() const { return QString(); }
    };

QTM_END_NAMESPACE
#endif
