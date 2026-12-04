/* qpixmap.h -- PORT SUBSTITUTE for Qt's pixmap.  Hb/Qt raster machinery is
 * genuinely absent from this workspace, so the handle carries no pixels and
 * every pixel operation fail-closes; the class exists so the genuine
 * icon-cache / menu-icon code paths compile and export their symbols. */
#ifndef __HS_STUB_QPIXMAP_H__
#define __HS_STUB_QPIXMAP_H__
#include <stub_any.h>

#include <qglobal.h>

class CFbsBitmap;

class QPixmap : virtual public StubAny {
public:
    QPixmap() {}
    template<class T> QPixmap(const T&) {}
    template<class T1, class T2> QPixmap(const T1&, const T2&) {}
    template<class T1, class T2, class T3> QPixmap(const T1&, const T2&, const T3&) {}
    virtual ~QPixmap() {}
    bool isNull() const { return true; }
    /* Genuine Qt/S60 API (qbitmap.h shape); fail-closed: no pixels. */
    static QPixmap fromSymbianCFbsBitmap(CFbsBitmap* /*aBitmap*/)
        { return QPixmap(); }
    void setAlphaChannel(const QPixmap& /*aMask*/) {}
    };

#endif // __HS_STUB_QPIXMAP_H__
