/* qfile.h -- PORT SUBSTITUTE.  Qt is not in this workspace, so the genuine
 * sources' <QFile> spelling resolves here.  One member is real: exists() asks
 * the genuine file server instead of answering, because the unmodified
 * sources branch on it -- main.cpp:204-226 decides the ROM-to-c: database
 * copy with it (a false answer then runs the wallpaper-originals copier),
 * hsrecoverymanager.cpp:77-78 decides the crash-recovery restore with it.
 * A constant answer chooses those branches for them.
 *
 * The probe is RFs::Connect + RFs::Entry -- the genuine EFSRV client surface
 * this image already imports (efsrvu.def ordinals 68 and 233) and the same
 * query Qt's own Symbian file engine makes for an existence test.  The answer
 * comes from the mounted volume through the genuine file server (variable
 * ELOCD/F32 stack over the port media PDD, genuine/elocd/elocd_port.cpp), not
 * from this header.  Everything else stays fail-closed: no copy, no read, no
 * permission change, nothing fabricated.
 */
#ifndef __QT_SHIM_QFILE_H__
#define __QT_SHIM_QFILE_H__
#include <qglobal.h>
#include <qstring.h>
#include <f32file.h>

/* The file server resolves the drive letter, the path and 8.3/vs-lowercase
 * spelling itself, so EFalse here means the volume does not have that file
 * (or no session could be opened), never that the shim decided to say so.
 * The QString holding the name is 8-bit, the file server takes UTF-16, hence
 * the widening copy; a name longer than the buffer is truncated to a miss,
 * which is the fail-closed direction. */
inline bool QFileShimExistsOnFileServer(const char* aName)
    {
    if (!aName || !*aName)
        return false;
    RFs fs;
    if (fs.Connect() != KErrNone)
        return false;
    TBuf<256> name;
    for (const char* p = aName; *p && name.Length() < name.MaxLength(); ++p)
        name.Append(TChar((TUint)(TUint8)*p));
    TEntry entry;
    const TInt r = fs.Entry(name, entry);
    fs.Close();
    return r == KErrNone;
    }

class QFile
    {
public:
    enum Permission { ReadOwner = 1, WriteOwner = 2, ExeOwner = 4 };
    typedef int Permissions;
    QFile() {}
    explicit QFile(const QString& aName) : iName(aName) {}
    bool exists() const { return QFileShimExistsOnFileServer(iName.toLocal8Bit()); }
    void setFileName(const QString& aName) { iName = aName; }
    QString fileName() const { return iName; }
    bool copy(const QString&) { return false; }
    static bool copy(const QString&, const QString&) { return false; }
    bool remove() { return false; }
    bool setPermissions(Permissions) { return false; }
    bool open(int) { return false; }
    void close() {}
private:
    QString iName;
    };
#endif
