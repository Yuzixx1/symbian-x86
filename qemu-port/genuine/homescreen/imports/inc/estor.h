// estor.h -- PORT SUBSTITUTE.
//
// The genuine store client (estor.h) is not in this workspace; the unmodified
// contentstorage sources reach the stream store through the genuine
// s32*.h headers in upstream-symbian/oss.FCL.sf.os.persistentdata, which this
// build's prefix header (homescreen_prefix.h) makes visible.  This file only
// has to absorb the genuine <estor.h> include spellings (e.g. bafl's
// bautils.h) so they never reach the incomplete substitute headers in the
// uikon/gdi import trees.
#ifndef __HS_ESTOR_SUBSTITUTE_H__
#define __HS_ESTOR_SUBSTITUTE_H__

#include <s32std.h>
#include <s32mem.h>
#include <s32file.h>

#endif // __HS_ESTOR_SUBSTITUTE_H__
