/* qstandarditemmodel.h -- PORT SUBSTITUTE: the genuine caitemmodel.h chain
 * names QAbstractItemModel (not QStandardItemModel) as CaItemModel's base;
 * this header exists only so any <QStandardItemModel> spelling resolves to a
 * complete, fail-closed type. */
#ifndef __QT_SHIM_QSTANDARDITEMMODEL_H__
#define __QT_SHIM_QSTANDARDITEMMODEL_H__
#include <stub_any.h>
#include <qabstractitemmodel.h>
class QStandardItem;
class QStandardItemModel : public QAbstractItemModel
    {
public:
    explicit QStandardItemModel(QObject* aParent = 0)
        : QAbstractItemModel(aParent) {}
    ~QStandardItemModel() {}
    QModelIndex index(int, int, const QModelIndex& = QModelIndex()) const
        { return QModelIndex(); }
    QModelIndex parent(const QModelIndex&) const { return QModelIndex(); }
    int rowCount(const QModelIndex& = QModelIndex()) const { return 0; }
    int columnCount(const QModelIndex& = QModelIndex()) const { return 0; }
    QVariant data(const QModelIndex&, int = Qt::DisplayRole) const
        { return QVariant(); }
    };
#endif
