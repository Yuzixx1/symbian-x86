/* Genuine FEATMGRSERVER.EXE link layout.
   Same loader-visible EXE bases as ../link_exe.ld (code 0x400000, data
   0x500000).  The export pad is kept out: featmgrserver.mmp has no deffile, and
   the kernel loader rejects an export directory on a non-DLL image
   (kernelhwsrv/kernel/eka/variant/e32load.cpp).  C++ static initialisers are
   discarded for the same reason as the DLL scripts -- this port has no crt to
   run them and the PE2 image has no section to hold .init_array. */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) }
    . = 0x00500000;
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : {
        *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*)
        *(.init_array) *(.fini_array) *(.ctors) *(.dtors) *(.genuine_exp)
    }
}
