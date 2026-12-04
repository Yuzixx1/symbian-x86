/* qvariant.h -- PORT SUBSTITUTE for the Qt variant type. */
#ifndef __QT_SHIM_QVARIANT_H__
#define __QT_SHIM_QVARIANT_H__

#include <qglobal.h>
#include <qstring.h>
#include <qlist.h>
#include <qhash.h>

class QVariant
    {
public:
    QVariant() : iInt(0), iBool(false), iIsString(false) {}
    QVariant(int aValue) : iInt(aValue), iBool(aValue != 0), iIsString(false) {}
    QVariant(bool aValue) : iInt(aValue ? 1 : 0), iBool(aValue), iIsString(false) {}
    QVariant(const char* aValue)
        : iStr(aValue ? aValue : ""), iInt(0), iBool(true), iIsString(true) {}
    QVariant(const QString& aValue)
        : iStr(aValue), iInt(0), iBool(!aValue.isEmpty()), iIsString(true) {}
    bool toBool() const { return iBool; }
    int toInt() const { return iInt; }
    QString toString() const { return iStr; }
    bool isValid() const { return iIsString || iInt != 0 || iBool; }
private:
    QString iStr;
    int iInt;
    bool iBool;
    bool iIsString;
    };

typedef QList<QVariant> QVariantList;
typedef QHash<QString, QVariant> QVariantHash;
typedef QHash<QString, QVariant> QVariantMap;

#endif // __QT_SHIM_QVARIANT_H__
