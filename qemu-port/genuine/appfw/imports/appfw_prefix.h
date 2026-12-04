// appfw_prefix.h -- PORT GLUE, not upstream source.
//
// Force-included (-include) into every appfw translation unit, including the
// compiled-in APMIME units.  Same role as genuine/aplist/imports/aplist_prefix.h:
// the genuine sources were written against a finished epoc32/include where an
// including module's header chain had already pulled in components they call
// but do not include.  This port has no such chain, so the substitute
// declarations for the absent components are made visible up front.
//
// Nothing here shadows a real tree header: every file is either a genuine
// upstream header or one of genuine/appfw/imports/inc/.
#ifndef __APPFW_PREFIX_H__
#define __APPFW_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

// ECOM (genuine header, ossrv pluginfw Framework/inc).
#include <ecom/ecom.h>

// BAFL file utilities (genuine header, ossrv apputils).
#include <bautils.h>

// ESTOR: absent component, substituted by this chunk
// (imports/estor_stub.cpp, headers in imports/inc/).
#include <s32strm.h>
#include <s32buf.h>
#include <s32std.h>
#include <s32file.h>
#include <s32mem.h>
#include <estor.h>

#endif // __APPFW_PREFIX_H__
