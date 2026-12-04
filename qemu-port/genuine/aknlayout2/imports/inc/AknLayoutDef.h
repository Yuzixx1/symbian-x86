/* AknLayoutDef.h -- owned header substitute for genuine/aknlayout2.
 *
 * The genuine AknLayoutDef.h (legacy AknLayout layout-system types) is not
 * present anywhere in this read-only source tree, but the generated CDL
 * customisation headers (layoutpack.cdl.common.h etc.) include it.  In the
 * genuine tree TAknLayoutId -- the only type those headers actually use --
 * is defined by the genuine AknLayout2Id.h
 * (uiresources_pub/layout_id_definitions_api), which carries the real
 * enumerator values (EAknLayoutIdELAF=0, EAknLayoutIdABRW=1,
 * EAknLayoutIdAPAC=2).  This substitute just forwards to it so both
 * spellings resolve without a conflicting redefinition.
 */
#ifndef AKNLAYOUTDEF_H__
#define AKNLAYOUTDEF_H__
#include <AknLayout2Id.h>
#endif // AKNLAYOUTDEF_H__
