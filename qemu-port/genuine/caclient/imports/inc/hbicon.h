/* hbicon.h -- PORT SUBSTITUTE for the Hb icon class.  Hb is genuinely
 * absent; the handle carries only its name and a nominal size so the
 * genuine icon-cache / menu-icon code paths compile and fail closed
 * (isNull() true, no pixels). */
#ifndef __CACLIENT_SHIM_HBICON_H__
#define __CACLIENT_SHIM_HBICON_H__
#include <qglobal.h>
#include <qstring.h>
#include <qsize.h>
#include <qgeometry.h>

#include <qicon.h>
#include <qpixmap.h>
class QColor;
class QColor;
class HbIcon;
class HbIcon
    {
public:
    enum IconSize { DefaultSize };
    HbIcon() {}
    HbIcon(const QString& aIconName) : iName(aIconName) {}
    HbIcon(const char* aIconName) : iName(aIconName) {}
    HbIcon(const QIcon&) {}
    HbIcon(const QPixmap&) {}
    HbIcon(const HbIcon& aOther) : iName(aOther.iName) {}
    HbIcon& operator=(const HbIcon& aOther)
        { iName = aOther.iName; return *this; }
    ~HbIcon() {}

    QString iconName() const { return iName; }
    void setSize(const QSizeF& aSize) { iSize = aSize; }
    QSizeF size() const { return iSize; }
    bool isNull() const { return iName.isEmpty(); }
    QPixmap pixmap() const;
    void setColor(const QColor&) {}
    void addProportionalBadge(int /*aAlign*/, const HbIcon& /*aBadge*/,
                              const QSizeF& /*aSize*/ = QSizeF()) {}
    void addProportionalBadge(int /*aAlign*/, const HbIcon& /*aBadge*/,
                              qreal /*aRatio*/ = 0) {}
private:
    QString iName;
    QSizeF iSize;
    };

#endif // __CACLIENT_SHIM_HBICON_H__
