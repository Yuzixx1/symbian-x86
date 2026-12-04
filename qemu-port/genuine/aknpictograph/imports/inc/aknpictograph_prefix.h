/* aknpictograph_prefix.h -- port glue (genuine/aknpictograph/imports/inc).

   Force-included (-include) ahead of the genuine source, filling the slot the
   device build's epoc32/include/bldvariant.hrh occupies: the variant feature
   header that declares KFeatureIdJapanesePicto. See bldvariant.hrh next to
   this file for why it is absent from this workspace and where the genuine
   id value comes from.

   This is the same recipe genuine/eikalert/build_eikalert.py uses for the
   headers a finished epoc32/include would already have provided. Nothing
   else is declared here: no PictographAPI shape, no feature answer. */
#include <bldvariant.hrh>
