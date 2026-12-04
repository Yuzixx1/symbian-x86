// ecompatchdata.cpp -- the one @SYMPatchable data constant of ecompatchdata.lib.
//
// EComPatchData.h declares `IMPORT_C extern const TInt KListImplBufferSize` and
// says in so many words why the definition cannot live next to its users: the
// compiler would inline it and the device builder could no longer patch it.  The
// reference build emits that definition from the .hby data file
// (Group/ecompatchconstants.hby), which is not a compilable source, so the ECOM
// images link against nothing.
//
// The value is not invented: ecompatchconstants.hby documents it in the same
// file that declares the macro --
//   "The default value of KListImplBufferSize is 2048."
//   "#define ECOM_PATCHDATA_KLISTIMPLBUFFERSIZE 2048"  (line 46, commented out)
// so this file states the documented default as the definition.  Changing the
// number here is exactly the job the `patchdata` tool does on the reference
// image.
#include <e32std.h>
#include "EComPatchData.h"

const TInt KListImplBufferSize = 2048;
