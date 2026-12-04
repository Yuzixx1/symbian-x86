/* aknpictographimpl_prefix.h -- port glue
   (genuine/aknpictographimpl/imports/inc).

   Force-included (-include) ahead of the genuine sources, so the declarations a
   finished epoc32/include would already have put in scope are in scope. This is
   the same slot genuine/aknpictograph/imports/inc/aknpictograph_prefix.h fills
   for bldvariant.hrh; here it carries the two declarations the genuine pictograph
   sources reach *implicitly* through CONE's headers.

   The pictograph sources include <coemain.h>/<coecntrl.h>/<eikenv.h> in the
   order they do, and CONE's own headers (
   lafagnosticuifoundation/cone/inc/COEMAIN.H -> COETEXTDRAWER.H -> GULALIGN.H,
   and .../COESCHEDULER.H) name two types that on a device build come from the
   SDK headers earlier in the *component's* translation units:

     * CParaFormat (with its nested TAlignment enum) -- used by
       GULALIGN.H's TGulAlignment member declarations. genuine CONE/UIKON TUs
       see it because they #include the text-format layers first; the pictograph
       TUs do not, and no header they include declares it. The port's
       declarations-only substitute for the ETEXT format layers
       (genuine/uikon/imports/inc/frmtlay.h, port glue in the same sense this
       file is) supplies it, with no inline body and no data.

     * CBaActiveScheduler -- the base of CONE's CCoeScheduler. The port's
       declarations-only substitute genuine/uikon/imports/inc/baerrhan.h
       supplies it for the same reason (it is a BAFL class; BAFL's genuine eabi
       def is a provider here, so a call to it binds like any other import).

   Nothing about pictographs, and nothing of the genuine code, is declared here:
   the include of these two substitutes is the whole file, plus the assertions
   that they really did the job, so a future header shuffle cannot silently
   turn a missing declaration into an empty translation unit. */
#ifndef __AKNPICTOGRAPHIMPL_PREFIX_H__
#define __AKNPICTOGRAPHIMPL_PREFIX_H__

#include <baerrhan.h>   // CBaActiveScheduler  (port substitute, declarations only)
#include <frmtlay.h>    // CParaFormat         (port substitute, declarations only)

#endif // __AKNPICTOGRAPHIMPL_PREFIX_H__
