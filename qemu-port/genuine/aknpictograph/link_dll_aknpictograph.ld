/* Genuine AKNPICTOGRAPH DLL link layout.
   Same bases and section set as ../link_dll.ld (code 0x400000, data 0x500000,
   so pack_multi accepts the ELF).  C++ static initialisers are DISCARDED: the
   genuine unit compiled here (AknPictographInterface.cpp) has two file-scope
   _LIT literals and emits .rodata only, but the PE2 image has no section to
   hold .init_array and this port has no crt to run it -- the same choice
   ../aknskinsrv/link_dll_aknskinsrv.ld makes. */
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
