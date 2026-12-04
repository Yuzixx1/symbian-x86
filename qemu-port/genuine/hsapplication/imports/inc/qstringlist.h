/* qstringlist.h -- PORT SUBSTITUTE for the Qt string list. */
#ifndef __QT_SHIM_QSTRINGLIST_H__
#define __QT_SHIM_QSTRINGLIST_H__

#include <qglobal.h>
#include <qstring.h>
#include <qlist.h>

typedef QList<int> QList_int;

class QStringList
    {
public:
    typedef QString Type;
    QStringList() {}
    QStringList(const char* aValue) { if (aValue) iList.append(QString(aValue)); }
    QStringList(const QString& aValue) { iList.append(aValue); }
    void append(const QString& aValue) { iList.append(aValue); }
    QStringList& operator<<(const QString& aValue)
        { iList.append(aValue); return *this; }
    int count() const { return iList.count(); }
    bool isEmpty() const { return iList.isEmpty(); }
    QString operator[](int aIndex) const { return iList[aIndex]; }
    const QString& at(int aIndex) const { return iList[aIndex]; }
    int size() const { return iList.count(); }
private:
    QList<QString> iList;
    };

#endif // __QT_SHIM_QSTRINGLIST_H__
