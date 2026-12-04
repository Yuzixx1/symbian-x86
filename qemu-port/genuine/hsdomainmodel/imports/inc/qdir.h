/* qdir.h -- PORT SUBSTITUTE (no file I/O machinery is wired; existence
 * queries report false/empty). */
#ifndef __QT_SHIM_QDIR_H__
#define __QT_SHIM_QDIR_H__
#include <stub_any.h>
#include <qglobal.h>
#include <qstring.h>
#include <qstringlist.h>
#include <qlist.h>
class QFileInfo;
typedef QList<QFileInfo> QFileInfoList;
class QDir : virtual public StubAny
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
    bool mkpath(const QString&) const { return false; }
    static bool setCurrent(const QString&) { return false; }
    static const char* separator() { return "/"; }
    static QString toNativeSeparators(const QString& aPath) { return aPath; }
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
