/* casoftwareregistry_prefix.h -- force-included into every translation unit
 * of the genuine casoftwareregistry build (build_casoftwareregistry.py
 * passes -include).  Same role as the hsmenuservice prefix: the component
 * was written against a finished epoc32/include with Qt/Hb present; those
 * runtimes are genuinely absent here, so the Qt/Hb spellings resolve into
 * imports/inc/ substitutes and the contentstorage_api genuine headers
 * (casoftwareregistry.h/cauninstallnotifier.h/cadefs.h) are the GENUINE
 * upstream ones, with MenuUtils binding positionally to the genuine
 * cautilsu.def ordinals.
 *
 * All substitute bodies are fail-closed and live in imports/qt_stubs.cpp,
 * imports/scr_stubs.cpp, imports/hb_stubs.cpp, imports/hs_stubs.cpp and
 * imports/port_shims.cpp.
 */
#ifndef __CASOFTWAREREGISTRY_PREFIX_H__
#define __CASOFTWAREREGISTRY_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

// Q_ASSERT as the genuine Qt macro behaves (panics on failure); defined here
// so it exists before any Qt substitute header is included.  The substitute
// qglobal.h leaves it alone when already defined.
#ifndef Q_ASSERT
#define Q_ASSERT(x) \
    do { if (!(x)) { User::Panic(_L("caswrassert"), __LINE__); } } \
    while (0)
#endif

#endif // __CASOFTWAREREGISTRY_PREFIX_H__
