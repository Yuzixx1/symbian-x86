/* Genuine AKNPICTOGRAPHIMPL DLL link layout.
   Same bases and section set as ../link_dll.ld (code 0x400000, data 0x500000,
   so pack_multi accepts the ELF).  C++ static initialisers are DISCARDED: the
   genuine units compiled here reach the generated const tables in
   AknPictographDefinitions.h through plain function calls, they emit no
   file-scope object with a constructor, and the PE2 image has no section to
   hold .init_array and this port has no crt to run it -- the same choice
   ../aknpictograph/link_dll_aknpictograph.ld and
   ../aknskinsrv/link_dll_aknskinsrv.ld make. */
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
