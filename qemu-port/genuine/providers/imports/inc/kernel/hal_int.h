/* Port shim: the genuine HAL sources include <kernel/hal_int.h>, which the
   Symbian build exports to epoc32/include/kernel/.  kernelhwsrv/ is read-only,
   so this substitute (genuine/providers/imports/inc/kernel/) forwards to the
   real header the same way genuine/hal/shim/kernel/hal_int.h does. */
#include "../../../../../kernelhwsrv/halservices/hal/inc/hal_int.h"
