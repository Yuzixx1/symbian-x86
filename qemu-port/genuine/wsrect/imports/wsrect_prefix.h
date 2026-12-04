// wsrect_prefix.h -- PORT GLUE, not upstream source.
//
// Force-included (-include) into the WSRECT translation unit.  Same role as
// genuine/guifixture/imports/guifixture_prefix.h: make the base declarations
// visible before the genuine component headers are pulled in.  Every file
// included here is a real tree header; nothing is shadowed.
#ifndef __WR_WSRECT_PREFIX_H__
#define __WR_WSRECT_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

#endif // __WR_WSRECT_PREFIX_H__
