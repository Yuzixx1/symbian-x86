/* qvariant.h -- PORT SUBSTITUTE for the Qt variant type. */
#ifndef __QT_SHIM_QVARIANT_H__
#define __QT_SHIM_QVARIANT_H__
#include <stub_any.h>

#include <qglobal.h>
#include <qstring.h>
#include <qlist.h>
#include <qhash.h>

class QChar;
class QVariant : public StubAny
    {
public:
    enum Type
        {
        Invalid = 0, Bool = 1, Int = 2, Char = 7, String = 10,
        StringList = 11, List = 12, Map = 13
        };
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
    QList<QVariant> toList() const { return QList<QVariant>(); }
    template<class T> T value() const { return T(); }
    Type type() const { return iIsString ? String : (iBool ? Bool : Invalid); }
    bool isValid() const { return iIsString || iInt != 0 || iBool; }
    template<class T> QVariant(const T&) : iInt(0), iBool(false), iIsString(false) {}
private:
    QString iStr;
    int iInt;
    bool iBool;
    bool iIsString;
    };

#include <qscopedpointer.h>

typedef QList<QVariant> QVariantList;
typedef QHash<QString, QVariant> QVariantHash;
typedef QHash<QString, QVariant> QVariantMap;

#endif // __QT_SHIM_QVARIANT_H__
