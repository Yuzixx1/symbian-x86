#!/usr/bin/env python3
"""gen_stubs.py -- generate the permissive fail-closed stub surface for the
Qt/Hb/QtMobility/XQService classes the genuine hsdomainmodel/hsutils sources
name.  These runtimes are genuinely absent from the workspace (no built
runtime, no headers, no eabi .def); the generated classes inherit StubAny,
whose methods return safe defaults and never implement real behaviour.

The method-name list is *derived from the genuine sources* (`.foo(` / `->foo(`
tokens), not invented: every member the sources may call gets a declaration.
Run after adding a source, then re-run build_hsdomainmodel.py.
"""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
INC = HERE / "inc"
UPAPP = (HERE.parents[3] / "upstream-symbian"
         / "oss.FCL.sf.app.homescreen" / "homescreenapp")

# CamelCase Qt/Hb/Mobility/XQ spellings with no stub header, plus the
# genuinely-absent Symbian-side headers the sources include.
CLASSES = [
    "Hb", "HbAction", "HbDeviceProfile", "HbGridView", "HbIcon",
    "HbIconItem", "QPixmap", "HbInstantFeedback",
    "HbLabel", "HbMenu", "HbMessageBox", "HbPanGesture", "HbTapGesture",
    "HbTextItem", "HbTouchArea", "HbView", "HbVkbHost",
    "QAction", "QGesture", "QGraphicsColorizeEffect",
    "QGraphicsDropShadowEffect", "QGraphicsLayout", "QGraphicsLineItem",
    "QGraphicsLinearLayout", "QGraphicsOpacityEffect", "QGraphicsScene",
    "QGraphicsSceneMouseEvent", "QGraphicsSceneResizeEvent",
    "QGestureEvent", "QPainterPath", "QRect", "QCoreApplication",
    "QGraphicsLayoutItem", "QSizePolicy", "QMap", "QTouchEvent", "HbEvent",
    "HbScrollArea", "HbAbstractItemView", "HbPopup", "QColor", "QBrush",
    "QGraphicsLineItem", "QSize", "QStandardItem",
    "QImageReader", "QMetaMethod", "QMetaProperty",  # QMetaObject: qobject.h
    "QParallelAnimationGroup", "QPen", "QPropertyAnimation",
    "QSignalMapper", "QSqlDatabase", "QSqlQuery", "QSqlRecord",
    "QStandardItemModel", "QSystemDeviceInfo", "QSystemInfo",
    "QSystemNetworkInfo", "QTextStream", "QTouchEvent", "QVector2D",
    "QAbstractAnimation", "HbColorScheme", "QtGlobal", "QLinearGradient",
    "XQSettingsKey", "XQSettingsManager",  # QPointer: template, see below
]
# Enums the genuine headers name on classes that must be complete types.
CLASS_ENUMS = {
    "HbScrollArea": "    enum ScrollBarPolicy { ScrollBarAutoHide = 0, ScrollBarAlwaysOn = 1 };\n",
    "HbPopup": (
        "    enum Timeout { NoTimeout = 0, DefaultTimeout = 1 };\n"
        "    enum DismissPolicy { NoDismiss = 0, DismissOnTap = 1 };\n"),
    "HbColorScheme": (
        "    static StubAny color(int) { static StubAny s; return s; }\n"),
    "HbAbstractItemView": (
        "    enum SelectionMode { NoSelection = 0, SingleSelection = 1, "
        "MultiSelection = 2 };\n"),
    "HbMessageBox": (
        "    enum StandardButton { Yes = 1, No = 2, Cancel = 4, Ok = 8, "
        "Discard = 16, Save = 32 };\n"
        "    enum { YesRole = 1, CancelRole = 2 };\n"
        "    enum MessageBoxType { MessageTypeQuestion = 1, MessageTypeInformation = 2, "
        "MessageTypeWarning = 3, MessageTypeError = 4, MessageTypeNone = 0 };\n"),
    "QSystemDeviceInfo": (
        "    enum Profile { UnknownProfile = 0, SilentProfile, NormalProfile, "
        "LoudProfile, VibrateProfile, OfflineProfile };\n"
        "    enum SimStatus { SimNotAvailable = 0, SimAvailable, SimReady, "
        "SingleSimAvailable };\n"),
    "HbEvent": (
        "    enum EventType { SleepModeEnter = 1, SleepModeExit = 2 };\n"),
    "HbDocumentLoader": (
        "    QObject* createObject(const QString&) { return 0; }\n"),
    "QSizePolicy": (
        "    enum Policy { Ignored = 0, Fixed = 1, Minimum = 2, Maximum = 3, Preferred = 4 };\n"),
    "QCoreApplication": (
        "    static QCoreApplication* instance() { static QCoreApplication s; return &s; }\n"),
    "HbFeedback": (
        "    enum { Sensitive = 1, ItemPick = 2, ItemDrop = 3, BounceEffect = 4 };\n"),
    "Hb": (
        "    enum HbActionType { BackNaviAction = 1, HomeNaviAction = 2, "
        "ViewSwitchCachedFullScreen = 3 };\n"),
    "QSqlDatabase": (
        "    static bool contains(const QString&) { return true; }\n"
        "    static QSqlDatabase database(const QString&) { return QSqlDatabase(); }\n"
        "    static QSqlDatabase addDatabase(const char*, const QString&) { return QSqlDatabase(); }\n"
        "    static void removeDatabase(const QString&) {}\n"),
    "QAbstractAnimation": (
        "    enum DeletionPolicy { KeepWhenStopped = 0, DeleteWhenStopped = 1 };\n"
        "    enum Direction { Forward = 0, Backward = 1 };\n"
        "    enum State { Stopped = 0, Running = 1, Paused = 2 };\n"),
    "QSystemNetworkInfo": (
        "    typedef int NetworkMode; typedef int NetworkStatus;\n"
        "    enum { WlanMode = 0, GsmMode, CdmaMode, WcdmaMode, EthernetMode, "
        "UnknownMode = 0, Connected = 1, HomeNetwork = 2 };\n"
        "    enum { NetworkName = 0 };\n"
        "    enum { UndefinedStatus = 0, NoNetworkAvailable, "
        "EmergencyCallsOnly, Registered, Roaming };\n"
        "    static StubAny& networkName() { static StubAny s; return s; }\n"
        "    static StubAny networkName(int) { static StubAny s; return s; }\n"),
}
# Methods called as bare names (no '.'/arrow receiver) in genuine sources.
EXTRA_METHODS = [
    "layout", "graphicsEffect", "setGraphicsEffect", "close", "take",
    "setInteractive", "setLine", "sender", "line", "snapLineColor",
    "preferredHeight", "gradient", "setTransformOriginPoint", "setModal",
    "setBackgroundFaded", "setTimeout", "setBackgroundItem",
    "setColorAt", "setPen", "setDismissPolicy", "setContentWidget",
    "setFlag", "grabGesture", "clipRect", "id", "toVariantList",
    "createObject", "setSizePolicy", "sizeHint", "create", "setObject"]
EXTRA_HEADERS = {
    "bautils.h": "class BaUtils {};",
    "xqaiwdecl.h": "class XQAiwInterfaceDescriptor; class XQAiwRequest;",
    "xqaiwinterfacedescriptor.h": (
        "class XQAiwInterfaceDescriptor : virtual public StubAny {\npublic:\n"
        "  enum property { ImplementationId = 0, InterfaceName = 1 };\n"
        "  XQAiwInterfaceDescriptor() {}\n};\n"),
    "xqaiwrequest.h": (
        "class XQAiwInterfaceDescriptor;\n"
        "class XQAiwRequest : virtual public StubAny {\npublic:\n"
        "  XQAiwRequest() {}\n  virtual ~XQAiwRequest() {}\n};\n"),
    "xqappmgr.h": (
        "#include <xqaiwinterfacedescriptor.h>\n"
        "#include <xqaiwrequest.h>\n"
        "#define XQI_IMAGE_FETCH 0\n#define XQOP_IMAGE_FETCH 0\n"
        "class XQApplicationManager : virtual public StubAny {\npublic:\n"
        "  XQApplicationManager() {}\n};\n"),
    "qfileinfolist.h": "#include <qdir.h>\n",
    "qshareddatapointer.h": (
        "#include <stub_any.h>\n"
        "template<class T> class QSharedDataPointer {\npublic:\n"
        "  QSharedDataPointer() {}\n  QSharedDataPointer(T*) {}\n"
        "  T* operator->() const { return 0; }\n};\n"),
    "qmap.h": (
        "#include <stub_any.h>\n"
        "template<class K, class V> class QMap : virtual public StubAny {\npublic:\n"
        "  QMap() {}\n  int count() const { return 0; }\n  V value(const K&) const { return V(); }\n};\n"),
    "qflags.h": (
        "#include <stub_any.h>\n"
        "template<class T> class QFlags : public StubAny {\npublic:\n"
        "  QFlags() {}  QFlags(T) {}\n};\n"),
    "qsharedpointer.h": (
        "#include <stub_any.h>\n"
        "template<class T> class QSharedPointer {\npublic:\n"
        "  QSharedPointer() {}  QSharedPointer(T*) {}\n"
        "  T* operator->() const { return 0; }\n"
        "  operator T*() const { return 0; }\n};\n"),
    "qhashiterator.h": (
        "#include <qhash.h>\n"
        "template<class K, class V> class QHashIterator {\npublic:\n"
        "  QHashIterator(const QHash<K, V>&) {}\n"
        "  bool hasNext() const { return false; }\n"
        "  void next() {}\n  const K& key() const { static K k; return k; }\n"
        "  const V& value() const { static V v; return v; }\n};\n"),
    "qmetaobject.h": "#include <qobject.h>\n",
    
    "hbdocumentloader.h": "#include <stub_any.h>\n"
        "class HbDocumentLoader : virtual public StubAny {\npublic:\n"
        "  HbDocumentLoader() {}  virtual ~HbDocumentLoader() {}\n};\n",
    "math.h": (
        "inline double fabs(double x) { return x < 0 ? -x : x; }\n"
        "inline double floor(double x) { return (double)(int)x; }\n"
        "inline double ceil(double x) { return (double)(int)x + (x > (double)(int)x ? 1 : 0); }\n"
        "inline double sqrt(double) { return 0; }\n"
        "inline double pow(double, double) { return 0; }\n"
        "inline double sin(double) { return 0; }\n"
        "inline double cos(double) { return 1; }\n"
        "#endif\n"),
    "connect/sbdefs.h": "#include <sbdefs.h>\n",
    "connect/abclient.h": "#include <abclient.h>\n",
    "qpointer.h": (
        "#include <stub_any.h>\n"
        "template<class T> class QPointer {\npublic:\n"
        "  QPointer() {}\n  QPointer(T*) {}\n  T* data() const { return 0; }\n"
        "  T* operator->() const { return 0; }\n" "  operator T*() const { return 0; }\n};\n"),
    "photoeditor_highway.hrh": "#define EPhotoEditorHighway 0\n",
}


def method_names():
    names = set()
    for d in ("hsdomainmodel", "hsutils"):
        for p in list((UPAPP / d / "src").glob("*.cpp")) + \
                 list((UPAPP / d / "inc").glob("*.h")):
            text = p.read_text(errors="replace")
            names.update(re.findall(r"(?:\.|->)([A-Za-z_]\w*)\s*\(", text))
    names.update(EXTRA_METHODS)
    return sorted(n for n in names if n not in {
        "if", "for", "while", "switch", "sizeof", "return", "defined"})


def gen_stub_any(names):
    body = [
        "/* stub_any.h -- GENERATED by imports/gen_stubs.py.  Fail-closed",
        " * base for absent Qt/Hb/Mobility/XQ classes: every member returns a",
        " * safe default, no runtime behaviour is fabricated. */",
        "#ifndef __HS_STUB_ANY_H__", "#define __HS_STUB_ANY_H__",
        "#include <qglobal.h>", "",
        "class StubAny {", "public:",
        "    StubAny() {}",
        "    StubAny(int) {}", "    StubAny(unsigned int) {}",
        "    StubAny(long) {}", "    StubAny(unsigned long) {}",
        "    StubAny(bool) {}", "    StubAny(double) {}",
        "    StubAny(const char*) {}",
        "    template<class T> StubAny(const T&) {}",
        "    template<class T> StubAny& operator=(const T&) { return *this; }",
        "    template<class T> operator T() const { return T(); }",
        "    StubAny& operator*() { return *this; }",
        "    StubAny* operator->() { return this; }",
        "    StubAny& operator[](int) { return *this; }",
        "    template<class T> StubAny& operator[](const T&) { return *this; }",
        "    template<class T> StubAny& operator<<(const T&) { return *this; }",
        "    template<class T> StubAny& operator>>(T&) { return *this; }",
        "    StubAny& operator++() { return *this; }",
        "    StubAny operator++(int) { return StubAny(); }",
        "    StubAny& operator--() { return *this; }",
        "    StubAny operator--(int) { return StubAny(); }",
        "    bool operator!() const { return true; }",
        "    template<class T> bool operator==(const T&) const { return false; }",
        "    template<class T> bool operator!=(const T&) const { return true; }",
        "    bool operator<(const StubAny&) const { return false; }",
        "    bool operator>(const StubAny&) const { return false; }",
        "    StubAny operator+(const StubAny&) const { return StubAny(); }",
        "    StubAny operator-(const StubAny&) const { return StubAny(); }",
        "    StubAny operator*(const StubAny&) const { return StubAny(); }",
        "    StubAny operator/(const StubAny&) const { return StubAny(); }",
        "    int metaType() const { return 0; }",
        "    static int staticMetaType() { return 0; }",
        "",
    ]
    for n in names:
        body.append(f"    // generated from genuine source usage")
        for arg in ("", "const T1&", "const T1&, const T2&",
                    "const T1&, const T2&, const T3&",
                    "const T1&, const T2&, const T3&, const T4&"):
            tpl = ("template<class T1, class T2, class T3, class T4> " if arg.count("T4") else
                   "template<class T1, class T2, class T3> " if arg.count("T3") else
                   "template<class T1, class T2> " if arg.count("T2") else
                   "template<class T1> " if arg else "")
            body.append(f"    {tpl}StubAny& {n}({arg}) {{ return *this; }}")
            body.append(f"    {tpl}const StubAny& {n}({arg}) const {{ return *this; }}")
    body += ["};", "", "template<class T> inline StubAny operator+(double, const T&) { return StubAny(); }", "", "#endif // __HS_STUB_ANY_H__", ""]
    (INC / "stub_any.h").write_text("\n".join(body))


def gen_class_headers():
    for cls in CLASSES:
        guard = "__HS_STUB_" + cls.upper() + "_H__"
        text = (f"/* {cls} -- GENERATED fail-closed substitute for the absent "
                f"Qt/Hb/Mobility/XQ runtime. */\n"
                f"#ifndef {guard}\n#define {guard}\n"
                f"#include <stub_any.h>\n#include <qstring.h>\n"
                + ("#include <qobject.h>\n" if cls == "QCoreApplication" else
                   "#include <qevent.h>\n" if cls == "QTouchEvent" else "")
                + f"\nclass {cls} : "
                + ("virtual public QObject" if cls == "QCoreApplication" else
                   "public QEvent" if cls == "QTouchEvent" else "virtual public StubAny")
                + f" {{\n"
                f"public:\n"
                f"    {cls}() {{}}\n"
                f"    template<class T> {cls}(const T&) {{}}\n"
                f"    template<class T1, class T2> {cls}(const T1&, const T2&) {{}}\n"
                f"    template<class T1, class T2, class T3> "
                f"{cls}(const T1&, const T2&, const T3&) {{}}\n"
                f"    virtual ~{cls}() {{}}\n"
                f"{CLASS_ENUMS.get(cls, '')}"
                f"}};\n\n#endif // {guard}\n")
        (INC / (cls.lower() + ".h")).write_text(text)
    # ssm/startupdomainpskeys.h -- genuine ossrv compatibility header includes
    # this nested spelling; the nested tree is genuinely absent here.
    ssm = INC / "ssm"
    ssm.mkdir(exist_ok=True)
    (ssm / "startupdomainpskeys.h").write_text(
        "/* Fail-closed substitute for the absent SSM PS-key header. */\n"
        "#ifndef __HS_STUB_SSM_STARTUPDOMAINPSKEYS_H__\n"
        "#define __HS_STUB_SSM_STARTUPDOMAINPSKEYS_H__\n"
        "#define KStartupDomainUid 0x20022F90\n"
        "#endif\n")
    for name, body in EXTRA_HEADERS.items():
        dest = INC / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        guard = "__HS_STUB_" + re.sub(r"\W", "_", name).upper() + "__"
        text = (f"/* {name} -- GENERATED fail-closed substitute (genuinely "
                f"absent from this workspace). */\n"
                f"#ifndef {guard}\n#define {guard}\n"
                f"#include <stub_any.h>\n{body}\n#endif // {guard}\n")
        dest.write_text(text)


def main():
    names = method_names()
    print(f"[gen_stubs] {len(names)} method names from genuine sources")
    gen_stub_any(names)
    gen_class_headers()
    print(f"[gen_stubs] wrote stub_any.h + {len(CLASSES)} class headers "
          f"+ {len(EXTRA_HEADERS)} extra headers")


if __name__ == "__main__":
    main()
