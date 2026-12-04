/* Port startup entry point for the ELOCAL.FSY image.

   An E32 DLL is never started as a process: the loader only needs a valid
   in-code entry slot, and for a DLL that slot is E32Dll(TDllReason), which
   returns KErrNone (0).  Real work begins at the exported entry point,
   CreateFileSystem (sfat/sl_main.cpp:39).  No genuine source is replaced. */
.section .text.start,"ax",@progbits
.globl _start
.type _start, @function
_start:
    xorl %eax, %eax
    ret
.size _start, .-_start
.section .note.GNU-stack,"",@progbits
