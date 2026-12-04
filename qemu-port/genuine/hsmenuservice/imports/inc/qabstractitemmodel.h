/* qabstractitemmodel.h -- PORT SUBSTITUTE for the Qt item-model base the
 * genuine CaItemModel derives.  Only the virtual surface the caclient header
 * overrides and the QModelIndex value type the hsmenuserviceprovider sources
 * pass are declared; no model behaviour is fabricated. */
#ifndef __QT_SHIM_QABSTRACTITEMMODEL_H__
#define __QT_SHIM_QABSTRACTITEMMODEL_H__
#include <qglobal.h>
#include <qobject.h>
#include <qvariant.h>
#include <qnamespace.h>
#include <qgeometry.h>
#include <qsharedpointer.h>
class QModelIndex
    {
public:
    QModelIndex() : iRow(-1), iCol(-1), iModel(0) {}
    QModelIndex(int aRow, int aCol, void* aModel = 0)
        : iRow(aRow), iCol(aCol), iModel(aModel) {}
    int row() const { return iRow; }
    int column() const { return iCol; }
    bool isValid() const { return iRow >= 0 && iCol >= 0; }
    int iRow, iCol;
    void* iModel;
    };
class QAbstractItemModel : public QObject
    {
public:
    explicit QAbstractItemModel(QObject* aParent = 0) : QObject(aParent) {}
    virtual ~QAbstractItemModel() {}
    virtual QModelIndex index(int aRow, int aColumn,
                              const QModelIndex& aParent = QModelIndex()) const = 0;
    virtual QModelIndex parent(const QModelIndex& aChild) const = 0;
    virtual int rowCount(const QModelIndex& aParent = QModelIndex()) const = 0;
    virtual int columnCount(const QModelIndex& aParent = QModelIndex()) const = 0;
    virtual QVariant data(const QModelIndex& aIndex,
                          int aRole = Qt::DisplayRole) const = 0;
    virtual bool hasChildren(const QModelIndex& = QModelIndex()) const
        { return false; }
    };
#endif
