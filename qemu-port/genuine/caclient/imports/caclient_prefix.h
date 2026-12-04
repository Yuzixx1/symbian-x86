/* caclient_prefix.h -- force-included into every translation unit of the
 * genuine caclient build (build_caclient.py passes -include).  Plays the
 * role epoc32/include played on the reference SDK: the component's headers
 * were written against a finished epoc32/include that carried the Qt/Hb/
 * QtMobility/XQService headers.  Those runtimes are NOT in this workspace
 * (no sources, no headers, no eabi .def anywhere -- verified by find), so
 * the Qt and Hb include spellings resolve into imports/inc/ substitutes
 * that declare exactly the surface the unmodified genuine sources name.
 * All substitute bodies are fail-closed, living in imports/caclient_stubs.cpp,
 * imports/caclient_moc.cpp and imports/port_shims.cpp.
 */
#ifndef __HS_CACLIENT_PREFIX_H__
#define __HS_CACLIENT_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

// The genuine headers rely on epoc32-style transitive Qt includes; the
// substitute tree is the epoc32/include stand-in, so force the core surface
// here before any genuine header is seen.
#include <qglobal.h>
#include <qstring.h>
#include <qlist.h>
#include <qmap.h>
#include <qhash.h>
#include <qstringlist.h>
#include <qvariant.h>
#include <qobject.h>
#include <qmetatype.h>
#include <qsharedpointer.h>
#include <qshareddata.h>
#include <qmutex.h>
#include <qdebug.h>
#include <exception>
#include <qcache.h>

#endif // __HS_CACLIENT_PREFIX_H__
