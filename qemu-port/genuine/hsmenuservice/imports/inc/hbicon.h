/* hbicon.h -- PORT SUBSTITUTE for the absent Orbit HbIcon (no Hb sources, no
 * headers, no eabi .def in this workspace).  Declares exactly the surface the
 * unmodified hsmenuserviceprovider sources call; bodies are fail-closed in
 * imports/qt_stubs.cpp. */
#ifndef __QT_SHIM_HBICON_H__
#define __QT_SHIM_HBICON_H__
#include <qglobal.h>
#include <qstring.h>
#include <qgeometry.h>
#include <qnamespace.h>
#include <qpainter.h>
#include <qicon.h>
class HbIcon
    {
public:
    HbIcon();
    HbIcon(const QString& aIconName);
    HbIcon(const HbIcon& aOther);
    HbIcon& operator=(const HbIcon& aOther);
    ~HbIcon();
    void setSize(const QSizeF& aSize);
    QSizeF size() const;
    void addProportionalBadge(Qt::Alignment aAlignment, const HbIcon& aBadge,
                              const QSizeF& aSizeRatio);
    void paint(QPainter* aPainter, const QRectF& aRect,
               Qt::AspectRatioMode aAspectRatio = Qt::IgnoreAspectRatio,
               Qt::Alignment aAlignment = Qt::AlignCenter,
               QIcon::Mode aMode = QIcon::Normal,
               QIcon::State aState = QIcon::Off) const;
    bool isNull() const;
private:
    QString iIconName;
    QSizeF iSize;
    };
#endif
