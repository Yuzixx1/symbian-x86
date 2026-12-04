// OpenSystemTrace.h -- SUBSTITUTE for the OST (ulogger) trace header.
//
// The OST trace layer is not in this tree: the FBS source includes
// traces_FBSCLI/OstTraceDefinitions.h -> <OpenSystemTrace.h>, which belongs to
// the closed OST/Ulogger component.  Its trace-compiler flag
// (OST_TRACE_COMPILER_IN_USE) is commented out in the Genuine
// OstTraceDefinitions.h, so every OST_*/OstTrace* use in the sources is inside
// a FBS_OST_IF/FBS_OST_VERBOSE macro that expands to nothing (fbstrace.h).
// An empty header therefore matches the real build's behaviour, with no trace
// output and nothing invented.
#ifndef __OPENSYSTEMTRACE_H_STUB__
#define __OPENSYSTEMTRACE_H_STUB__

// OST_TRACE_COMPILER_IN_USE is deliberately not defined: traces compile out.

#endif
