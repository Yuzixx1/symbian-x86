/* stdlib.h -- freestanding substitute used by the FreeType rasterizer build.
 * Valid C and C++. The heap functions are implemented in port_shims.cpp
 * over the port's static arena (the same convention as the gdi/fbs port
 * shims: the port installs no RAllocator on user threads). */
#ifndef FREETYPE_PORT_STDLIB_H
#define FREETYPE_PORT_STDLIB_H

#include <stddef.h>

#define EXIT_SUCCESS 0
#define EXIT_FAILURE 1

#ifdef __cplusplus
extern "C" {
#endif
void*  malloc(size_t n);
void*  calloc(size_t n, size_t sz);
void*  realloc(void* p, size_t n);
void   free(void* p);
void   qsort(void* base, size_t n, size_t sz,
             int (*cmp)(const void*, const void*));
void   exit(int) __attribute__((__noreturn__));
long   atol(const char* s);
long   labs(long v);
int    abs(int v);
#ifdef __cplusplus
}
#endif

#endif /* FREETYPE_PORT_STDLIB_H */
