/* setjmp.h -- freestanding substitute for ftstdlib.h's <setjmp.h>.
 * FreeType's longjmp uses always jump with value 1 and always test
 * setjmp() == 0, so gcc's restricted __builtin_setjmp/__builtin_longjmp
 * pair is sufficient and needs no platform asm. */
#ifndef FREETYPE_PORT_SETJMP_H
#define FREETYPE_PORT_SETJMP_H

typedef void* jmp_buf[16];

#define setjmp(env) __builtin_setjmp(env)
#define longjmp(env, val) __builtin_longjmp((env), 1)

#endif
