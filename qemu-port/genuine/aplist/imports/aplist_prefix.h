// aplist_prefix.h -- PORT GLUE, not upstream source.
//
// Force-included (-include) into every APLIST/APSERV translation unit, including
// the compiled-in APMIME units.  The genuine per-component headers in this tree
// were written against a finished epoc32/include: APSSTART.CPP calls
// REComSession::FinalClose() and APMREC.CPP calls
// REComSession::CreateImplementationL() without including <ecom.h>, and
// apmime/DATASTOR.H uses CDictionaryStore / RDictionaryReadStream / BaflUtils
// without including <estor.h> / <bautils.h>.  On the reference SDK the including
// module's own header chain had always pulled those in first.  This port has no
// such chain, so the missing includes are pulled in up front -- the same
// "prefix header" role epoc32/include played, and the same approach
// genuine/uikon/build_uikon.py takes. ESTOR is now genuine: its public headers
// come from the store component's INC directory on the include path.
//
// Nothing here shadows a real tree header: every file included is either a
// genuine header from upstream-symbian/ or one of genuine/aplist/imports/inc.
#ifndef __AP_APLIST_PREFIX_H__
#define __AP_APLIST_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

// ECOM (genuine header, oss.FCL.sf.os.ossrv/lowlevellibsandfws/pluginfw).
#include <ecom.h>

// BAFL resource/file utilities (genuine header, ossrv apputils).
#include <bautils.h>

// ESTOR: the genuine stream store (genuine/estor -> genuine/build/ESTOR.DLL).
// Its public headers come from the store component's own INC directory, on the
// include path ahead of this prefix; the substitutes this prefix used to
// declare are gone.
#include <s32strm.h>
#include <s32buf.h>
#include <s32std.h>
#include <s32file.h>

#endif // __AP_APLIST_PREFIX_H__
