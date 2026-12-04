/* Genuine CAUTILS.DLL link layout.  Same bases and section set
   as genuine/casoftwareregistry/link_casoftwareregistry.ld (code 0x400000,
   data 0x500000 so pack_multi accepts the ELF), plus the C++
   static-initialiser discard the proven genuine/eikctl/link_dll_eikctl.ld
   uses: no crt runs them in the PE2 image, so init_array/fini_array/ctors/
   dtors are dropped (function-local statics keep their guard-based
   initialisation). */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) *(.genuine_exp) }
    . = 0x00500000;
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : {
        *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*)
        *(.init_array) *(.fini_array) *(.ctors) *(.dtors)
    }
}
