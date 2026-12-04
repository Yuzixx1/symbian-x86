/* qfileinfo.h -- PORT SUBSTITUTE. */
#ifndef __QT_SHIM_QFILEINFO_H__
#define __QT_SHIM_QFILEINFO_H__
#include <qglobal.h>
#include <qstring.h>
class QFileInfo
    {
public:
    QFileInfo() {}
    explicit QFileInfo(const QString& aPath) : iPath(aPath) {}
    QString absolutePath() const { return iPath; }
    QString absoluteFilePath() const { return iPath; }
    QString filePath() const { return iPath; }
    QString fileName() const;
    bool exists() const { return false; }
    bool isDir() const { return false; }
private:
    QString iPath;
    };
#endif
