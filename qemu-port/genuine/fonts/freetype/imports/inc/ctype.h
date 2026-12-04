/* ctype.h -- freestanding substitute for ftstdlib.h's <ctype.h>.
 * Table-free inline classification; ASCII only, which is all FreeType's
 * name-table / syntax parsing uses. */
#ifndef FREETYPE_PORT_CTYPE_H
#define FREETYPE_PORT_CTYPE_H

static __inline int isalnum(int c)
    { return ((c >= '0' && c <= '9') || (c >= 'a' && c <= 'z') ||
              (c >= 'A' && c <= 'Z')); }
static __inline int isalpha(int c)
    { return ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')); }
static __inline int isdigit(int c) { return c >= '0' && c <= '9'; }
static __inline int islower(int c) { return c >= 'a' && c <= 'z'; }
static __inline int isupper(int c) { return c >= 'A' && c <= 'Z'; }
static __inline int isspace(int c)
    { return c == ' ' || (c >= '\t' && c <= '\r'); }
static __inline int isxdigit(int c)
    { return isdigit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'); }
static __inline int tolower(int c)
    { return (c >= 'A' && c <= 'Z') ? c + ('a' - 'A') : c; }
static __inline int toupper(int c)
    { return (c >= 'a' && c <= 'z') ? c - ('a' - 'A') : c; }

#endif
