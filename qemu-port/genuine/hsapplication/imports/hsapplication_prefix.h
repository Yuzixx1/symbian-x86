/* hsapplication_prefix.h -- force-included into every translation unit of
 * the genuine hsapplication build (build_hsapplication.py passes -include).
 * Plays the role epoc32/include played on the reference SDK: the component's
 * headers were written against a finished epoc32/include that carried the
 * Qt/Hb/QtMobility/XQService headers.  Those runtimes are NOT in this
 * workspace (no sources, no headers, no eabi .def anywhere -- verified by
 * find), so the Qt and Hb include spellings resolve into imports/inc/
 * substitutes that declare exactly the surface the unmodified genuine
 * sources name.
 * All substitute bodies are fail-closed, living in imports/qt_stubs.cpp,
 * imports/hs_stubs.cpp and imports/port_shims.cpp.
 */
#ifndef __HS_HSAPPLICATION_PREFIX_H__
#define __HS_HSAPPLICATION_PREFIX_H__

#include <e32std.h>
#include <e32base.h>
#include <baerrhan.h>     // CBaActiveScheduler for coescheduler.h (coemain.h)
#include <frmtlay.h>      // CParaFormat for gulalign.h (the uikon chunk's
                          // CParaFormat substitute; e32frm.h is not in the
                          // workspace)

// freestanding: the genuine main.cpp's QtFatalMsg branch calls abort()
extern "C" void abort(void);

#endif // __HS_HSAPPLICATION_PREFIX_H__
