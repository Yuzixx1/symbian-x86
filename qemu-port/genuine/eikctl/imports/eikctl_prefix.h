// eikctl_prefix.h -- PORT GLUE, not upstream source.
// Force-included (-include) into every EIKCTL/EIKCOCTL translation unit, the
// same role genuine/uikon/imports/uikon_prefix.h and avkon_prefix.h play for
// their layers: the genuine sources assume a finished epoc32/include.
#ifndef __AK_EIKCTL_PREFIX_H__
#define __AK_EIKCTL_PREFIX_H__
#include <e32std.h>
#include <e32base.h>
#include <babitflags.h>
#include <badesca.h>
#include <baerrhan.h>
#include <mparser.h>
#include <barsread.h>
#include <barsc.h>
#include <bautils.h>
#include <txtfrmat.h>
#include <frmtlay.h>
#include <txtrich.h>
#include <vwsdef.h>
#include <viewclipartner.h>
#include <apadef.h>
#include <ecom.h>
#include <apparc.h>
#include <apacmdln.h>
#include <apgcli.h>
#include <apgtask.h>
#include <apgaplst.h>
#include <apgwgnam.h>
#include <apgicnfl.h>
#include <messagewindow.h>
#include <fepbase.h>
#include <coeaip.h>              // Cone's FEP-aware editor interfaces

// The genuine APPARC.H in this tree does not declare MSaveObserver, but the
// genuine EIKDOC.H derives CEikDocument from it.  uikon's apparc substitute
// has the type, yet forcing that header in would shadow the genuine APPARC
// APIs the rest of this layer uses; declare the one nested type up front.
class MSaveObserver
    {
public:
    enum TSaveType { ESave = 0, EAutoSave, EExitSave };
    virtual void SaveL(TSaveType aSaveType) = 0;
    };

// Feature-manager UIDs used by the list boxes (Japanese/Chinese variants);
// featurevariant.h is not part of this workspace's package set.
const TInt KFeatureIdJapanese = 0x102831E4;
const TInt KFeatureIdChinese  = 0x102831E5;
const TInt KFeatureIdPenSupport = 0x102831E6;
const TInt KFeatureIdUiTransitionEffects = 0x102831E7;

#include <s32stor.h>
#endif
