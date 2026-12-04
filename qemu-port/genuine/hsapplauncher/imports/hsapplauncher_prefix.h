/* hsapplauncher_prefix.h -- force-included into every translation unit of
 * the genuine hsapplicationlauncher build (build_hsapplauncher.py passes
 * -include).  Plays the role epoc32/include played on the reference SDK:
 * the component's headers were written against a finished epoc32/include.
 *
 * Substitute surfaces declared by this chunk (see imports/inc/ssm/): the
 * genuine SSM package is not in this workspace, so <ssm/...> resolves here.
 */
#ifndef __HS_HSAPPLAUNCHER_PREFIX_H__
#define __HS_HSAPPLAUNCHER_PREFIX_H__

#include <e32std.h>
#include <e32base.h>
#include <ssm/ssmstate.h>             // PORT SUBSTITUTE (SSM not in workspace)
#include <ssm/ssmdomaindefs.h>        // PORT SUBSTITUTE (SSM not in workspace)
#include <ssm/ssmstateawaresession.h> // PORT SUBSTITUTE (SSM not in workspace)

#endif // __HS_HSAPPLAUNCHER_PREFIX_H__
