/* qdir.h -- PORT SUBSTITUTE (no file I/O machinery is wired; existence
 * queries report false/empty). */
#ifndef __QT_SHIM_QDIR_H__
#define __QT_SHIM_QDIR_H__
#include <qglobal.h>
#include <qstring.h>
#include <qstringlist.h>
#include <qlist.h>
#include <qfileinfo.h>
class QFileInfo;
typedef QList<QFileInfo> QFileInfoList;
class QDir
    {
public:
    enum Filter
        {
        NoFilter = 0,
        Files = 1,
        AllDirs = 2,
        NoDotAndDotDot = 4,
        Dirs = 8
        };
    QDir() {}
    explicit QDir(const QString& aPath) : iPath(aPath) {}
    bool exists() const { return false; }
    void setFilter(int) {}
    QString absoluteFilePath(const QString& aName) const
        { return iPath.isEmpty() ? aName : iPath + QString("/") + aName; }
    bool mkpath(const QString&) const { return false; }
    static bool setCurrent(const QString&) { return false; }
    static QFileInfoList drives();
    QStringList entryList(int aFilters = NoFilter) const;
    QFileInfoList entryInfoList(int aFilters = NoFilter) const;
    QFileInfoList entryInfoList(const QStringList&) const;
    QString absolutePath() const { return iPath; }
    QString path() const { return iPath; }
private:
    QString iPath;
    };
#endif
