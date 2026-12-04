// avkon_prefix.h -- PORT GLUE, not upstream source.
//
// Force-included (-include) into every AvKon translation unit, the same role
// genuine/uikon/imports/uikon_prefix.h plays for the UIKON layer: the genuine
// sources were written against a finished epoc32/include and assume headers
// the tree keeps elsewhere (or does not ship at all) were already pulled in.
// Substitute declarations for absent libraries live in
// genuine/avkon/imports/inc; nothing here shadows a real tree header.
#ifndef __AK_AVKON_PREFIX_H__
#define __AK_AVKON_PREFIX_H__

#include <e32std.h>
#include <e32base.h>

// UIKON layer (genuine/uikon/imports/uikon_prefix.h's declarations)
#include <babitflags.h>
#include <badesca.h>
#include <baerrhan.h>
#include <txtfrmat.h>
#include <frmtlay.h>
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

// Cone's FEP interfaces: this workspace's cone COEINPUT.H carries only the
// forward declarations; coeaip.h (this chunk's substitute) completes them
// before any AvKon header references the classes.
#include <coeinput.h>
#include <coeaip.h>
#include <coefep.h>
#include <msaveobserver.h>
#include <bldvariant.hrh>

#endif // __AK_AVKON_PREFIX_H__