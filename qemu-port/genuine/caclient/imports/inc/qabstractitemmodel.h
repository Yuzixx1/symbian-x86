/* qabstractitemmodel.h -- PORT SUBSTITUTE for Qt's item-model base and
 * QModelIndex.  The model machinery is fail-closed; the genuine
 * CaItemModel overrides index/parent/data and those overrides are the
 * compiled genuine code.  The emitted signals are bodied empty. */
#ifndef __CACLIENT_SHIM_QABSTRACTITEMMODEL_H__
#define __CACLIENT_SHIM_QABSTRACTITEMMODEL_H__
#include <qglobal.h>
#include <qstring.h>
#include <qlist.h>
#include <qvariant.h>
#include <qobject.h>

class QModelIndex
    {
public:
    QModelIndex() : iRow(-1), iCol(-1), iInternal(0) {}
    QModelIndex(int aRow, int aCol, void* aInternal = 0)
        : iRow(aRow), iCol(aCol), iInternal(aInternal) {}
    int row() const { return iRow; }
    int column() const { return iCol; }
    bool isValid() const { return iRow >= 0 && iCol >= 0; }
    void* internalPointer() const { return iInternal; }
    const void* constInternalPointer() const { return iInternal; }
    bool operator==(const QModelIndex& aOther) const
        { return iRow == aOther.iRow && iCol == aOther.iCol
                 && iInternal == aOther.iInternal; }
    bool operator!=(const QModelIndex& aOther) const
        { return !(*this == aOther); }
private:
    int iRow;
    int iCol;
    void* iInternal;
    };

typedef QList<QModelIndex> QModelIndexList;

class QAbstractItemModel : public QObject
    {
public:
    explicit QAbstractItemModel(QObject* aParent = 0) : QObject(aParent) {}
    virtual ~QAbstractItemModel() {}

    virtual QModelIndex index(int aRow, int aColumn,
        const QModelIndex& aParent = QModelIndex()) const = 0;
    virtual QModelIndex parent(const QModelIndex& aChild) const = 0;
    virtual int rowCount(const QModelIndex& aParent = QModelIndex()) const = 0;
    virtual int columnCount(const QModelIndex& aParent = QModelIndex())
        const = 0;
    virtual QVariant data(const QModelIndex& aIndex,
        int aRole = Qt::DisplayRole) const = 0;

public:
    // CaItemModelPrivate (a QObject, not a QAbstractItemModel) drives these
    // through m_q->, so the substitute keeps them public.
    QModelIndex createIndex(int aRow, int aCol, void* aInternal = 0) const
        { return QModelIndex(aRow, aCol, aInternal); }
    void layoutAboutToBeChanged() {}
    void layoutChanged() {}
    QList<QModelIndex> persistentIndexList() const
        { return QList<QModelIndex>(); }
    void changePersistentIndexList(const QList<QModelIndex>&,
                                   const QList<QModelIndex>&) {}
    void reset() {}
    void dataChanged(const QModelIndex&, const QModelIndex&) {}
    void beginResetModel() {}
    void endResetModel() {}
    void beginInsertRows(const QModelIndex&, int, int) {}
    void endInsertRows() {}
    void beginRemoveRows(const QModelIndex&, int, int) {}
    void endRemoveRows() {}
    };

#endif // __CACLIENT_SHIM_QABSTRACTITEMMODEL_H__
