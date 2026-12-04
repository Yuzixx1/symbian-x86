// ecom_prefix.h -- PORT GLUE, not upstream source.  Force-included (-include)
// for every ECOM source, the same role the SDK include root played for the
// reference build.
//
// The one piece this header used to supply, the TBitFlags32 stand-in class for
// CEComServer's special-event bits, is retired: EComServer.h:36 includes
// <babitflags.h>, and the genuine BAFL header (casefolded into INC_GEN/bafl by
// build_ecom.py, now that BAFL.DLL is a PE2 provider of these images) declares
// the genuine TBitFlags32 (TBitFlagsT<TUint32>) that the genuine sources
// expect.  Only the E32 include prelude remains.
#ifndef __ECOM_PREFIX_H__
#define __ECOM_PREFIX_H__

#include <e32std.h>
#include <e32cmn.h>
#include <e32base.h>

#endif // __ECOM_PREFIX_H__
