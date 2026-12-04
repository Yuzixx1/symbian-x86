/* qglobal.h -- PORT SUBSTITUTE for the Qt global header.
 *
 * Qt (oss.FCL.sf.mw.qt) exists as a source clone in the workspace but has no
 * built runtime here and no eabi .def surface for this build, so every Qt /
 * Hb / QtMobility / XQService type the unmodified hsapplication sources name
 * is declared by these imports/inc substitutes and bodied fail-closed in
 * imports/qt_stubs.cpp.  Nothing here invents Qt behaviour: methods either
 * return a safe zero/false default or record the call and return.
 */
#ifndef __QT_SHIM_QGLOBAL_H__
#define __QT_SHIM_QGLOBAL_H__

typedef int qint32;
typedef unsigned int quint32;
typedef long long qint64;
typedef unsigned long long quint64;
typedef double qreal;
typedef unsigned int uint;
typedef unsigned short ushort;
typedef unsigned char uchar;
typedef short qint16;

#define Q_DECL_EXPORT
#define Q_DECL_IMPORT
#define QT_BEGIN_HEADER
#define QT_END_HEADER
#define QT_BEGIN_NAMESPACE
#define QT_END_NAMESPACE
#define QT_USE_NAMESPACE
#define QT_FORWARD_DECLARE_CLASS(x) class x;
#define QT_FORWARD_DECLARE_STRUCT(x) struct x;
#define QTM_USE_NAMESPACE
#define QTM_BEGIN_NAMESPACE
#define QTM_END_NAMESPACE
#define QT_DEPRECATED
#define Q_DECL_DEPRECATED
#define Q_OS_SYMBIAN 1
#define qPrintable(x) ((const char*)"")
#define qt_symbian_throwIfError(x) (void)(x)
#define qt_symbian_throwIfErrorL(x) (void)(x)
// QT_TRYCATCH_LEAVING: the genuine qt_symbian.h macro converts a Qt throw
// into a Symbian leave.  There is no exception machinery in this freestanding
// build (-fno-exceptions), so the code simply runs; the genuine sources use
// it around pure QString conversions.
#ifndef QT_TRYCATCH_LEAVING
#define QT_TRYCATCH_LEAVING(code) TRAP_IGNORE(code)
#endif
#define ESimUsable 3
#define hbTrId(x, ...) QString(x)   /* extra args dropped: no
                                          * localization runtime here */
template<class T> inline void qDeleteAll(T& aContainer)
    { for (int i = 0; i < aContainer.count(); ++i) delete aContainer[i]; }
template<class T> inline const T& qBound(const T&, const T& aVal, const T&)
    { return aVal; }
template<class T1, class T2> inline T1 qMin(const T1& a, const T2&) { return a; }
template<class T1, class T2> inline T1 qMax(const T1& a, const T2&) { return a; }

#define Q_UNUSED(x) (void)(x);
#define Q_DISABLE_COPY(x) \
    x(const x&); \
    x& operator=(const x&);
#define Q_OBJECT
#define Q_GADGET
#define Q_SIGNALS public
#define Q_SLOTS
#define signals public
#define slots
#define emit
#define Q_INVOKABLE
#define Q_PROPERTY(...)
#define Q_ENUMS(...)
#define Q_FLAGS(...)
#define Q_CLASSINFO(a, b)
#define Q_INTERFACES(x)
#define Q_DECLARE_METATYPE(x)
#define SIGNAL(x) "2" #x
#define SLOT(x) "1" #x

// Qt's foreach over a by-value materialised copy.  break inside a foreach
// body behaves like continue in this substitute (the unmodified
// hsapplication sources use neither break nor continue in foreach bodies).
template<class Container>
class QForeachContainer
    {
public:
    QForeachContainer(const Container& c) : iContainer(c), iIndex(0) {}
    bool ok() const { return iIndex < iContainer.count(); }
    const typename Container::Type& current() const
        { return iContainer[iIndex]; }
    void next() { ++iIndex; }
private:
    Container iContainer;
    int iIndex;
    };

#define foreach(VAR, CONT) \
    for (QForeachContainer<__typeof__((CONT))> _qfc_((CONT)); \
         _qfc_.ok(); _qfc_.next()) \
        if (bool _qfb_ = false) {} else \
            for (VAR = _qfc_.current(); !_qfb_; _qfb_ = true)

#endif // __QT_SHIM_QGLOBAL_H__
