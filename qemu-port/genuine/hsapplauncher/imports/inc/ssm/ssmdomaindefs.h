/* ssmdomaindefs.h -- PORT SUBSTITUTE for <ssm/ssmdomaindefs.h>.
 *
 * The genuine header lives in the SSM package (system state management,
 * sf.mw.appsupport systemstatemgmt), which is NOT present in this workspace:
 * no source, no headers, no eabi .def anywhere in the tree (verified by
 * find).  Per the chunk convention this substitute declares only the surface
 * the unmodified hsapplicationlauncher sources name, and the stub session
 * body in ../../ssm_stubs.cpp ignores the value entirely (fail-closed, no
 * invented SSM logic).  The constant below is a PLACEHOLDER, not the genuine
 * SSM domain UID.
 */
#ifndef __SSM_DOMAINDEFS_H__
#define __SSM_DOMAINDEFS_H__

#include <e32std.h>

// SUBSTITUTE value.  Genuine KSM2GenMiddlewareDomain3 (the SSM middleware
// domain 3 the shutdown monitor attaches to) is defined by the missing SSM
// package; 0 is used here so nothing in this build silently looks genuine.
const TUid KSM2GenMiddlewareDomain3 = { 0x00000000 };

#endif // __SSM_DOMAINDEFS_H__
