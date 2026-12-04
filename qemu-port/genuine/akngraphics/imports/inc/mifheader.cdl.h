/* Port substitute for the CDL-toolchain-generated mifheader.cdl.h
   (generated from uiresources_plat/mif_header_cdl_api/inc/MifHeader.cdl on
   the reference build; this tree has no cdlcomp).  Declares only what the
   genuine AknIcon sources consume: the MIF bitmap-offset element and the
   MifHeader CDL instance entry points.  Implementations are link stubs. */
#ifndef __MIFHEADER_CDL_H__
#define __MIFHEADER_CDL_H__

#include <e32std.h>
#include <cdltypes.h>

struct TMifBitmapOffsetElement
    {
    TInt32 iOffset;     // header-relative offset to the icon data
    TInt32 iLength;     // combined length of the icon data
    };

namespace MifHeader
    {
    class CInstance
        {
    public:
        IMPORT_C static CInstance* NewL(const TDesC& aDllName, TInt aIndex);
        IMPORT_C static CInstance* NewLC(const TDesC& aDllName, TInt aIndex);
        virtual ~CInstance();
        virtual TCdlArray<TMifBitmapOffsetElement> indicies() const;
        };
    }

#endif /* __MIFHEADER_CDL_H__ */
