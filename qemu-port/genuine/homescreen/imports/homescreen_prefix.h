// homescreen_prefix.h -- force-included into every genuine homescreen
// contentstorage translation unit (build_homescreen.py passes -include).
// Plays the role epoc32/include played on the reference SDK: the component's
// headers were written against a finished epoc32/include and assume the
// stream store client headers are already visible.
#ifndef __HS_HOMESCREEN_PREFIX_H__
#define __HS_HOMESCREEN_PREFIX_H__

#include <e32std.h>
#include <e32base.h>
#include <s32strm.h>
#include <s32page.h>
#include <s32mem.h>
#include <s32file.h>
#include <s32mem.h>
#include <f32file.h>

// Substitute surfaces this build supplies for components not in this
// workspace (declared here so the genuine headers compile unmodified):
#include <sysutil.h>                  // PORT SUBSTITUTE (S60 SysUtil)
#include <driveinfo.h>                // PORT SUBSTITUTE (S60 DriveInfo)
#include <hbtextresolversymbian.h>    // PORT SUBSTITUTE (HB text resolver)
#include <usif/scr/scr.h>             // PORT SUBSTITUTE (SCR client)
#include <usif/sif/sifnotification.h> // PORT SUBSTITUTE (SIF notifier)

#endif // __HS_HOMESCREEN_PREFIX_H__
