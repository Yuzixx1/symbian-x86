/* sys/reent.h -- substitute for the estlib/newlib per-thread header.
 *
 * FTRAST2.CPP includes <sys/reent.h> immediately before calling
 * CloseSTDLIB() in the rasterizer destructor: on Symbian that call and its
 * declaration both come from the estlib C library. This port stages no
 * genuine estlib DLL, so the header carries the declaration (implemented as
 * a no-op in ../port_shims.cpp) and nothing else -- FTRAST2 uses no reent
 * state itself.
 */
#ifndef SYS_REENT_STUB_H
#define SYS_REENT_STUB_H

#ifdef __cplusplus
extern "C" {
#endif
void CloseSTDLIB(void);
#ifdef __cplusplus
}
#endif

#endif /* SYS_REND_STUB_H */
