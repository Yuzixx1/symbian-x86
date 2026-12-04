// plasma_prefix.h -- PORT GLUE, not upstream source.
//
// Force-included (-include) into the PLASMASHELL translation unit.  Same role
// the SDK epoc32/include root played on the original platform: make the base
// declarations visible before the genuine component headers are pulled in.
// Every file included here is a real tree header; nothing is shadowed.
#ifndef __PS_PLASMA_PREFIX_H__
#define __PS_PLASMA_PREFIX_H__

#include <e32std.h>
#include <e32base.h>
#include <e32debug.h>

#endif // __PS_PLASMA_PREFIX_H__
