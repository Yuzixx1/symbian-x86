/* Port substitute header (not Symbian source).

   The genuine HAL sources (halservices/hal/src/*.cpp) include
   <kernel/hal_int.h>, which the Symbian build exports to
   epoc32/include/kernel/.  This tree does not have an exported epoc32
   include root -- kernelhwsrv/ is read-only, so nothing may be written
   there.  This file exists only so the <kernel/...> spelling resolves, and
   forwards to the real header (hal/inc/hal_int.h), exactly like
   genuine/hal/shim/kernel/hal_int.h does. */
#include "../../../../../../kernelhwsrv/halservices/hal/inc/hal_int.h"
