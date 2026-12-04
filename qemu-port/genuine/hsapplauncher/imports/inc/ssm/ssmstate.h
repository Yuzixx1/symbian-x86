/* ssmstate.h -- PORT SUBSTITUTE for <ssm/ssmstate.h>.
 *
 * The genuine SSM package is not in this workspace (no source, no headers,
 * no eabi .def).  This substitute declares only the surface the unmodified
 * hsshutdownmonitor.cpp names: default-constructible TSsmState with
 * MainState(), plus the ESsmShutdown main-state it compares against.
 * ESsmShutdown's value below is a PLACEHOLDER -- the genuine enum value is
 * defined by the missing SSM package, so nothing here silently looks
 * genuine.  State() always returns a zero TSsmState, whose MainState() can
 * never equal ESsmShutdown, so the fail-closed stub session never reports a
 * system shutdown.
 */
#ifndef __SSM_STATE_H__
#define __SSM_STATE_H__

#include <e32std.h>

enum TSsmStateMainState
    {
    ESsmShutdown = 4          // SUBSTITUTE value (genuine SSM not in workspace)
    };

class TSsmState
    {
public:
    IMPORT_C TSsmState();
    IMPORT_C TUint16 MainState() const;
    IMPORT_C TUint16 SubState() const;
private:
    TUint16 iMainState;
    TUint16 iSubState;
    };

#endif // __SSM_STATE_H__
