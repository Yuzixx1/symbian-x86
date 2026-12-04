/* qservicemanager.h -- PORT SUBSTITUTE for the Qt Mobility service
 * framework (serviceframework package NOT in this workspace). */
#ifndef __QT_SHIM_QSERVICEMANAGER_H__
#define __QT_SHIM_QSERVICEMANAGER_H__
#include <qglobal.h>
#include <qmobilityglobal.h>
#include <qobject.h>
#include <qstring.h>
#include <qeventloop.h>
QTM_BEGIN_NAMESPACE
class QServiceManager : public QObject
    {
public:
    QServiceManager(QObject* aParent = 0) : QObject(aParent) {}
    bool addService(const QString&);        // bodied in ../qt_stubs.cpp
    QObject* loadInterface(const QString&); // bodied in ../qt_stubs.cpp
    };
QTM_END_NAMESPACE
#endif
