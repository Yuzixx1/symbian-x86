/* qtranslator.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QTRANSLATOR_H__
#define __QT_SHIM_QTRANSLATOR_H__
#include <qglobal.h>
#include <qobject.h>
#include <qstring.h>
#include <qlocale.h>
class QTranslator : public QObject
    {
public:
    QTranslator(QObject* aParent = 0) : QObject(aParent) {}
    bool load(const QString&, const QString& = QString()) { return false; }
    };
#endif
