/* qgeometry.h -- PORT SUBSTITUTE for QPointF/QSizeF/QRectF/QLineF. */
#ifndef __QT_SHIM_QGEOMETRY_H__
#define __QT_SHIM_QGEOMETRY_H__
#include <stub_any.h>
#include <qglobal.h>
class QPointF : virtual public StubAny
    {
public:
    QPointF() : iX(0), iY(0) {}
    QPointF(qreal aX, qreal aY) : iX(aX), iY(aY) {}
    qreal x() const { return iX; }
    qreal y() const { return iY; }
    void setX(qreal aX) { iX = aX; }
    void setY(qreal aY) { iY = aY; }
    qreal iX, iY;
    };
class QPoint : virtual public StubAny
    {
public:
    QPoint() : iX(0), iY(0) {}
    QPoint(int aX, int aY) : iX(aX), iY(aY) {}
    int x() const { return iX; }
    int y() const { return iY; }
    int iX, iY;
    };
class QSizeF : virtual public StubAny
    {
public:
    QSizeF() : iW(0), iH(0) {}
    QSizeF(qreal aW, qreal aH) : iW(aW), iH(aH) {}
    qreal width() const { return iW; }
    qreal height() const { return iH; }
    void setWidth(qreal aW) { iW = aW; }
    void setHeight(qreal aH) { iH = aH; }
    bool isValid() const { return iW >= 0 && iH >= 0; }
    bool isEmpty() const { return iW <= 0 || iH <= 0; }
    qreal iW, iH;
    };
class QRectF : virtual public StubAny
    {
public:
    QRectF() : iX(0), iY(0), iW(0), iH(0) {}
    QRectF(qreal aX, qreal aY, qreal aW, qreal aH) : iX(aX), iY(aY), iW(aW), iH(aH) {}
    template<class T1, class T2> QRectF(const T1&, const T2&) : iX(0), iY(0), iW(0), iH(0) {}
    QPointF topLeft() const { return QPointF(iX, iY); }
    QSizeF size() const { return QSizeF(iW, iH); }
    QPointF center() const { return QPointF(iX + iW / 2, iY + iH / 2); }
    qreal x() const { return iX; }
    qreal y() const { return iY; }
    qreal width() const { return iW; }
    qreal height() const { return iH; }
    qreal left() const { return iX; }
    qreal right() const { return iX + iW; }
    qreal top() const { return iY; }
    qreal bottom() const { return iY + iH; }
    qreal iX, iY, iW, iH;
    };
class QLineF : virtual public StubAny
    {
public:
    QLineF() {}
    QLineF(const QPointF& aP1, const QPointF& aP2) : iP1(aP1), iP2(aP2) {}
    QPointF p1() const { return iP1; }
    QPointF p2() const { return iP2; }
    qreal x1() const { return iP1.x(); }
    qreal y1() const { return iP1.y(); }
    qreal x2() const { return iP2.x(); }
    qreal y2() const { return iP2.y(); }
    void setLine(const QLineF& aLine) { iP1 = aLine.iP1; iP2 = aLine.iP2; }
    QPointF iP1, iP2;
    };
#endif
