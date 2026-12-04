/* stdio.h -- freestanding substitute used by the FreeType rasterizer build.
 * Valid C and C++. The genuine FREETYPE.MMP links estlib.lib (Symbian stdio
 * over RFs/RFile) and FTRAST2.CPP:1975 calls FT_New_Face with a pathname, so
 * FreeType 2.2.1's ANSI file stream (ftsystem.c FT_Stream_Open ->
 * fopen/fseek/fread/fclose) IS taken -- measured, not assumed. This port
 * stages no estlib DLL, so port_shims.cpp implements this exact surface over
 * the staged genuine EFSRV.DLL: FILE is an opaque 16-byte object holding an
 * RFs session + RFile sub-session (see SFtFile in port_shims.cpp); fopen
 * returns NULL on failure so FreeType reports the error honestly. */
#ifndef FREETYPE_PORT_STDIO_H
#define FREETYPE_PORT_STDIO_H

#include <stddef.h>

typedef struct __FT_FILE { unsigned char opaque[16]; } FT_FILE;
typedef FT_FILE FILE;

#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2

#ifdef __cplusplus
extern "C" {
#endif
FILE* fopen(const char* path, const char* mode);
int   fclose(FILE* f);
size_t fread(void* buf, size_t size, size_t n, FILE* f);
int   fseek(FILE* f, long off, int whence);
long  ftell(FILE* f);
int   sprintf(char* buf, const char* fmt, ...);
#ifdef __cplusplus
}
#endif

#endif /* FREETYPE_PORT_STDIO_H */
