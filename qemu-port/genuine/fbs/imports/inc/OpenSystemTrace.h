// OpenSystemTrace.h -- SUBSTITUTE for the OST (ulogger) trace header.
//
// The OST trace layer is not in this tree: the FBS sources include
// traces_FBSERV/OstTraceDefinitions.h -> <OpenSystemTrace.h>, which belongs to
// the closed OST/Ulogger component.
//
// Two upstream facts matter here:
//  * OstTraceDefinitions.h has OST_TRACE_COMPILER_IN_USE commented out, so the
//    per-file *Traces.h headers are not included and fbstrace.h's
//    FBS_OST_IF/FBS_OST_VERBOSE blocks expand to nothing.
//  * glyphatlas.cpp nevertheless calls OstTraceExt2/OstTraceExt5 and
//    OstTraceDefExt5 *unconditionally*, i.e. it only ever compiled in a
//    trace-compiler build where those macros were defined.
//
// This header therefore provides the OST macro surface as no-ops: the sources
// compile unmodified and emit no trace, which is what a non-tracing build does.
#ifndef __OPENSYSTEMTRACE_H_STUB__
#define __OPENSYSTEMTRACE_H_STUB__

// Trace categories / groups (names only; nothing is emitted).
#define OST_TRACE_CATEGORY_DEBUG 0
#define OST_TRACE_CATEGORY_CPU   1
#define TRACE_NORMAL   0
#define TRACE_BORDER   1
#define TRACE_FLOW     2

// Every OST_* trace macro the FBS sources name, defined to nothing.
#define OstTrace0(category, id, text)                                   ((void)0)
#define OstTrace1(category, id, text, a1)                               ((void)0)
#define OstTraceExt1(category, id, text, a1)                            ((void)0)
#define OstTraceExt2(category, id, text, a1, a2)                        ((void)0)
#define OstTraceExt3(category, id, text, a1, a2, a3)                    ((void)0)
#define OstTraceExt4(category, id, text, a1, a2, a3, a4)                ((void)0)
#define OstTraceExt5(category, id, text, a1, a2, a3, a4, a5)            ((void)0)
#define OstTraceDef0(category, group, id, text)                         ((void)0)
#define OstTraceDef1(category, group, id, text, a1)                     ((void)0)
#define OstTraceDefExt1(category, group, id, text, a1)                  ((void)0)
#define OstTraceDefExt2(category, group, id, text, a1, a2)              ((void)0)
#define OstTraceDefExt3(category, group, id, text, a1, a2, a3)          ((void)0)
#define OstTraceDefExt4(category, group, id, text, a1, a2, a3, a4)      ((void)0)
#define OstTraceDefExt5(category, group, id, text, a1, a2, a3, a4, a5)  ((void)0)

#endif
