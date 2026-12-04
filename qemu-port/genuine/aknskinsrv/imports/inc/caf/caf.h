/* caf/caf.h -- substitute for the Content Access Framework umbrella header.
   The genuine CAF component (caf2) is not present in this workspace; the
   genuine AknSkinSrv sources include it alongside <caf/cafplatform.h> for the
   same CContent/CData API, which caf/cafplatform.h in this chunk's
   imports/inc/ already declares.  The substitute therefore only chains to the
   platform header.  No symbols are declared here and none are invented. */
#ifndef CAF_CAF_H__
#define CAF_CAF_H__

#include <caf/cafplatform.h>

#endif // CAF_CAF_H__
