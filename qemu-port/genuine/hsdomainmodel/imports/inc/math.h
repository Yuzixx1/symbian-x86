/* math.h -- GENERATED fail-closed substitute (genuinely absent from this workspace). */
#ifndef __HS_STUB_MATH_H__
#define __HS_STUB_MATH_H__
#include <stub_any.h>
inline double fabs(double x) { return x < 0 ? -x : x; }
inline double floor(double x) { return (double)(int)x; }
inline double ceil(double x) { return (double)(int)x + (x > (double)(int)x ? 1 : 0); }
inline double sqrt(double) { return 0; }
inline double pow(double, double) { return 0; }
inline double sin(double) { return 0; }
inline double cos(double) { return 1; }
#endif

#endif // __HS_STUB_MATH_H__
