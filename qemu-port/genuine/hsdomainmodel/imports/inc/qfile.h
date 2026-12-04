/* qfile.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QFILE_H__
#define __QT_SHIM_QFILE_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qstring.h>
class QFile : virtual public StubAny
    {
public:
    enum Permission { ReadOwner = 1, WriteOwner = 2, ExeOwner = 4 };
    typedef int Permissions;
    QFile() {}
    explicit QFile(const QString& aName) : iName(aName) {}
    static bool exists(const QString&) { return false; }
    bool exists() const { return false; }
    void setFileName(const QString& aName) { iName = aName; }
    QString fileName() const { return iName; }
    bool copy(const QString&) { return false; }
    bool remove() { return false; }
    bool setPermissions(Permissions) { return false; }
    bool open(int) { return false; }
    void close() {}
private:
    QString iName;
    };
#endif
