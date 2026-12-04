/* qobject.h -- PORT SUBSTITUTE for the Qt object base class.
 *
 * Q_OBJECT expands to nothing (no moc in this build); the image-local
 * "signals" the genuine sources emit are bodied fail-closed in
 * imports/hs_stubs.cpp.  connect() records nothing and always reports
 * success, since there is no event delivery machinery to wire to.
 */
#ifndef __QT_SHIM_QOBJECT_H__
#define __QT_SHIM_QOBJECT_H__
#include <stub_any.h>

#include <qglobal.h>
#include <qnamespace.h>
#include <qstring.h>
#include <qlist.h>

class QEvent;
class QObject;

class QMetaObject : public StubAny
    {
public:
    const char* className() const { return "QObject"; }
    };

template<class T>
inline T qobject_cast(QObject* aObject)
    { return aObject ? static_cast<T>(aObject) : T(0); }

class QObject : public StubAny
    {
public:
    explicit QObject(QObject* aParent = 0) : iParent(aParent) {}
    virtual ~QObject() {}

    static bool connect(const QObject*, const char*, const QObject*,
                        const char*, Qt::ConnectionType = Qt::AutoConnection)
        { return true; }
    static bool disconnect(const QObject*, const char*, const QObject*,
                           const char*) { return true; }
    bool connect(const char*, QObject*, const char*,
                 Qt::ConnectionType = Qt::AutoConnection) { return true; }

    QObject* parent() const { return iParent; }
    void setParent(QObject* aParent) { iParent = aParent; }
    void installEventFilter(QObject*) {}
    void removeEventFilter(QObject*) {}
    QString objectName() const { return QString(); }
    void setObjectName(const QString&) {}
    const QMetaObject* metaObject() const { return &iMetaObject; }
    void deleteLater() {}

    virtual void* qt_metacast(const char*) { return 0; }
    virtual int qt_metacall(int, int, void**) { return 0; }
protected:
    virtual bool eventFilter(QObject*, QEvent*) { return false; }
    void postEvent(QEvent*) {}

private:
    QObject* iParent;
    QMetaObject iMetaObject;
    };

#endif // __QT_SHIM_QOBJECT_H__
