/* string.h -- freestanding substitute used by the FreeType rasterizer build.
 * Valid C and C++; extern "C" only under C++ so ftstdlib.h can include it
 * from freetype 2.2.1 C sources unmodified. */
#ifndef FREETYPE_PORT_STRING_H
#define FREETYPE_PORT_STRING_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif
void*  memchr(const void* s, int c, size_t n);
int    memcmp(const void* a, const void* b, size_t n);
void*  memcpy(void* dst, const void* src, size_t n);
void*  memmove(void* dst, const void* src, size_t n);
void*  memset(void* dst, int c, size_t n);
char*  strcat(char* dst, const char* src);
int    strcmp(const char* a, const char* b);
char*  strcpy(char* dst, const char* src);
size_t strlen(const char* s);
int    strncmp(const char* a, const char* b, size_t n);
char*  strncpy(char* dst, const char* src, size_t n);
char*  strrchr(const char* s, int c);
#ifdef __cplusplus
}
#endif

#endif /* FREETYPE_PORT_STRING_H */
