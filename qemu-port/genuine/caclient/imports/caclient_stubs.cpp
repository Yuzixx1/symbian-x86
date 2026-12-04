/* caclient_stubs.cpp -- stub bodies for the genuinely absent porting
 * providers (XQService, Hb icon runtime) that the genuine caclient sources
 * call but that have neither source nor def in the workspace.  Every stub
 * is fail-closed: empty results, no fabricated behaviour. */
#include <XQConversions>
#include <HbIcon>
#include <qpixmap.h>

// XQService conversions are absent from the workspace: empty QString out,
// null descriptor in.
QString XQConversions::s60DescToQString(const TDesC& /*aDesc*/)
    {
    return QString();
    }

// The genuine XQService returns a heap HBufC the caller reads with ->Des();
// with no XQService runtime there is nothing to convert from, so the null
// pointer is the fail-closed result (callers are reached only on the
// service-provider paths this build never executes).
HBufC* XQConversions::qStringToS60Desc(const QString& /*aQString*/)
    {
    return 0;
    }

// Hb is genuinely absent: no pixels behind an HbIcon handle.
QPixmap HbIcon::pixmap() const
    {
    return QPixmap();
    }
