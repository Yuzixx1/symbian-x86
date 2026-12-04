/* Entry slot for the LOCALFS.FSY image (genuine FAT32 file system as a PE2
   DLL).  An E32 DLL is never started as a process, so the loader only needs a
   valid in-code entry: the DLL entry E32Dll(TDllReason), which returns
   KErrNone.  Real work starts at the exported factory CreateFileSystem
   (sfat32/sl_main.cpp).  No genuine source is replaced. */
.section .text.start,"ax",@progbits
.globl _start
.type _start, @function
_start:
    xorl %eax, %eax
    ret
.size _start, .-_start
.section .note.GNU-stack,"",@progbits
