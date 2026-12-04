/* qgeometry.h -- PORT SUBSTITUTE for QPointF/QSizeF/QRectF/QLineF. */
#ifndef __QT_SHIM_QGEOMETRY_H__
#define __QT_SHIM_QGEOMETRY_H__
#include <qglobal.h>
class QPointF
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
class QPoint
    {
public:
    QPoint() : iX(0), iY(0) {}
    QPoint(int aX, int aY) : iX(aX), iY(aY) {}
    int x() const { return iX; }
    int y() const { return iY; }
    int iX, iY;
    };
class QSizeF
    {
public:
    QSizeF() : iW(0), iH(0) {}
    QSizeF(qreal aW, qreal aH) : iW(aW), iH(aH) {}
    qreal width() const { return iW; }
    qreal height() const { return iH; }
    qreal iW, iH;
    };
class QRectF
    {
public:
    QRectF() : iX(0), iY(0), iW(0), iH(0) {}
    QRectF(qreal aX, qreal aY, qreal aW, qreal aH) : iX(aX), iY(aY), iW(aW), iH(aH) {}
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
class QLineF
    {
public:
    QLineF() {}
    QLineF(const QPointF& aP1, const QPointF& aP2) : iP1(aP1), iP2(aP2) {}
    QPointF p1() const { return iP1; }
    QPointF p2() const { return iP2; }
    QPointF iP1, iP2;
    };
#endif
