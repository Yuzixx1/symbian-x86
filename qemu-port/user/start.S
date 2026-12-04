.section .text.start,"ax"
.global _start
/* The bounds are weak: images whose link script does not fold .init_array
   behind these symbols (e.g. the plain user/*.c apps on user/link.ld) link
   with both at 0 and the walk below is an empty [0,0) loop.  Images whose
   script DOES define them (link_wserv.ld, link_ewsrv.ld, link_wsrect.ld,
   link_guifixture.ld, ...) run their C++ static initialisers exactly once,
   here, before any app_main code -- the same point wserv_glue.cpp used to
   do it, so file-scope static TPoint/TSize/TRect/TRgb constants in genuine
   app images are real values at runtime (ph26 measured them silently zero
   before this: .init_array was folded into .data and nothing ran it). */
.weak __init_array_start
.weak __init_array_end
_start:
    call run_init_array
    call app_main
    push %eax
    call process_exit
    /* process_exit must never return; if it does, spin rather than fault. */
    jmp .

run_init_array:
    /* Walk [__init_array_start, __init_array_end) calling each entry.
       callee-saved regs are preserved for cdecl constructors; eax/ecx/edx
       are call-clobbered and reloaded each iteration. */
    push %ebx
    push %esi
    push %edi
    movl $__init_array_start, %esi
    movl $__init_array_end, %edi
.Linit_loop:
    cmpl %edi, %esi
    jae .Linit_done
    movl (%esi), %eax
    addl $4, %esi
    testl %eax, %eax
    je .Linit_loop
    call *%eax
    jmp .Linit_loop
.Linit_done:
    pop %edi
    pop %esi
    pop %ebx
    ret

.section .text,"ax"
.global ipc_wait_any
ipc_wait_any:
    xor %eax, %eax
    int $0x20
    ret

.global exec0
exec0:
    /* No-argument executive (e.g. Math::Random): number in EAX only. */
    push %ebx
    push %esi
    push %edi
    push %ebp
    mov 20(%esp), %eax
    int $0x21
    pop %ebp
    pop %edi
    pop %esi
    pop %ebx
    ret

.global exec2
exec2:
    /* Preserve all cdecl callee-saved registers across executive entry. */
    push %ebx
    push %esi
    push %edi
    push %ebp
    mov 20(%esp), %eax
    mov 24(%esp), %ecx
    mov 28(%esp), %edx
    int $0x21
    pop %ebp
    pop %edi
    pop %esi
    pop %ebx
    ret

.global process_exit
.global exec4
exec4:
    push %ebx
    push %esi
    push %edi
    push %ebp
    mov 20(%esp), %eax
    mov 24(%esp), %ecx
    mov 28(%esp), %edx
    mov 32(%esp), %ebx
    mov 36(%esp), %esi
    int $0x21
    pop %ebp
    pop %edi
    pop %esi
    pop %ebx
    ret

process_exit:
    mov 4(%esp), %ebx
    mov $0xffff8001, %ecx
    xor %edx, %edx
    xor %esi, %esi
    mov $115, %eax
    int $0x21
    /* exec 115 kills this thread. If a kernel ever returns from it, spin
       forever instead of falling through into garbage / raising Exc 06. */
    jmp .
.section .note.GNU-stack,"",@progbits
