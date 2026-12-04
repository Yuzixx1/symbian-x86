/* hsapplication_prefix.h -- force-included into every translation unit of
 * the genuine hsapplication build (build_hsapplication.py passes -include).
 * Plays the role epoc32/include played on the reference SDK: the component's
 * headers were written against a finished epoc32/include that carried the
 * Qt/Hb/QtMobility/XQService headers.  Those runtimes are NOT in this
 * workspace (no sources, no headers, no eabi .def anywhere -- verified by
 * find), so Qt, Hb and XQ include spellings resolve into imports/inc/ substitutes
 * that declare exactly the surface the unmodified genuine sources name.
 * All substitute bodies are fail-closed, living in imports/qt_stubs.cpp,
 * imports/hs_stubs.cpp and imports/port_shims.cpp.
 */
#ifndef __HS_HSAPPLICATION_PREFIX_H__
#define __HS_HSAPPLICATION_PREFIX_H__

#include <e32std.h>
#include <e32base.h>
// Tolerance headers: the genuine sources spell their Qt dependencies in many
// ways; these fail-closed substitutes are force-included everywhere so a
// missing include line in a genuine source cannot hide a provider.
#include <qvariant.h>
#include <qstringlist.h>
#include <qbytearray.h>
#include <qobject.h>
#include <qnamespace.h>
#include <qabstractanimation.h>
#include <hbicon.h>
#include <hbpopup.h>
#include <qcolor.h>
#include <qbrush.h>
#include <qlineargradient.h>
#include <qpixmap.h>
#include <qicon.h>
#include <hb.h>
#include <hbscrollarea.h>
#include <hbabstractitemview.h>
#include <qstandarditem.h>
#include <qgraphicsitem.h>
#include <qgraphicslineitem.h>
#include <qsize.h>
#include <qlinef.h>
#include <qflags.h>
#include <qhashiterator.h>
#include <qsharedpointer.h>
#include <qmetaobject.h>
#include <qcoreapplication.h>
#include <qpainterpath.h>
#include <qgestureevent.h>
#include <qgraphicslayout.h>
#include <qsqldatabase.h>
#include <qevent.h>
#include <qgraphicslayoutitem.h>
#include <qgraphicsscenemouseevent.h>
#include <qrect.h>
#include <qmap.h>
#include <qshareddatapointer.h>
#include <qsizepolicy.h>
#include <qfile.h>
#include <qtouchevent.h>
#include <stub_any.h>

#endif // __HS_HSAPPLICATION_PREFIX_H__
#include <xqsettingskey.h>
