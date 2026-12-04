/* xqconversions.h -- PORT SUBSTITUTE for the XQService utility surface the
 * genuine sources name.  XQService is genuinely absent from this workspace;
 * s60DescToQString is a pure data transformation (UTF-16 descriptor ->
 * substitute QString) supplied as port glue in imports/hb_stubs.cpp. */
#ifndef __CASOFTWAREREGISTRY_SHIM_XQCONVERSIONS_H__
#define __CASOFTWAREREGISTRY_SHIM_XQCONVERSIONS_H__

#include <e32std.h>
#include <qstring.h>

class XQConversions
    {
public:
    IMPORT_C static QString s60DescToQString(const TDesC& aDesc);
    };

#endif // __CASOFTWAREREGISTRY_SHIM_XQCONVERSIONS_H__
