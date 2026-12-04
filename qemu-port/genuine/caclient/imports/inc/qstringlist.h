/* qstringlist.h -- PORT SUBSTITUTE for the Qt string list. */
#ifndef __QT_SHIM_QSTRINGLIST_H__
#define __QT_SHIM_QSTRINGLIST_H__
#include <stub_any.h>

#include <qglobal.h>
#include <qstring.h>
#include <qlist.h>

typedef QList<int> QList_int;

class QStringList : virtual public StubAny
    {
public:
    typedef QString Type;
    QStringList() {}
    explicit QStringList(const QString& aValue) { append(aValue); }
    void append(const QString& aValue) { iList.append(aValue); }
    QStringList& operator<<(const QString& aValue)
        { iList.append(aValue); return *this; }
    int count() const { return iList.count(); }
    QString takeLast()
        {
        QString v = iList.count() ? iList[iList.count() - 1] : QString();
        iList.removeAt(iList.count() - 1);
        return v;
        }
    QString takeFirst() { return iList.takeFirst(); }
    void append(const QStringList& aOther)
        { for (int i = 0; i < aOther.count(); ++i) iList.append(aOther.at(i)); }
    bool isEmpty() const { return iList.isEmpty(); }
    QString operator[](int aIndex) const { return iList[aIndex]; }
    const QString& at(int aIndex) const { return iList[aIndex]; }
    int size() const { return iList.count(); }
private:
    QList<QString> iList;
    };

#endif // __QT_SHIM_QSTRINGLIST_H__
