/* charconvTraces.h -- STUB (import stub, owned by genuine/charconv/imports/).
 *
 * The genuine charconv.cpp includes the trace-compiler-generated
 * charconvTraces.h, which upstream does not ship (charconv_fw/traces/ has
 * only fixed_id.definitions and OstTraceDefinitions.h).  Without
 * OST_TRACE_COMPILER_IN_USE, opensystemtrace.h expands every OstTrace*
 * macro to nothing, so the trace-point identifiers the .h would define
 * (TRACE_DUMP, _ISBUILTINCHARACTERSET, ...) are only ever macro arguments
 * and are never evaluated.  An include guard is therefore the complete
 * stub; if a trace id is ever referenced outside a trace macro the build
 * fails loudly rather than inventing a wrong value.
 */
#ifndef __CHARCONVTRACES_H__
#define __CHARCONVTRACES_H__
#endif /* __CHARCONVTRACES_H__ */
