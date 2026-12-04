/* hsmenuservice_prefix.h -- force-included into every translation unit of
 * the genuine hsmenuserviceprovider build (build_hsmenuservice.py passes
 * -include).  Same role as the hsapplication/hsdomainmodel prefixes: the
 * component was written against a finished epoc32/include with Qt/Hb/
 * QtMobility present; those runtimes are genuinely absent here, so the Qt/Hb
 * spellings resolve into imports/inc/ substitutes and the caclient client-API
 * headers (cadefs.h/caentry.h/caquery.h/...) are the GENUINE upstream ones,
 * their member calls binding positionally to the genuine caclientu.def /
 * casoftwareregistryu.def ordinals.
 *
 * All substitute bodies are fail-closed and live in imports/qt_stubs.cpp,
 * imports/hs_stubs.cpp and imports/port_shims.cpp.
 */
#ifndef __HS_HSMENUSERVICE_PREFIX_H__
#define __HS_HSMENUSERVICE_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

// Q_ASSERT as the genuine Qt macro behaves (panics on failure); defined here
// so it exists before any Qt substitute header is included.  The substitute
// qglobal.h leaves it alone when already defined.
#ifndef Q_ASSERT
#define Q_ASSERT(x) \
    do { if (!(x)) { User::Panic(_L("hsmenusrvcassert"), __LINE__); } } \
    while (0)
#endif

#endif // __HS_HSMENUSERVICE_PREFIX_H__
