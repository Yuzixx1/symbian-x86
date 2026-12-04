/* Genuine FONTUTILS / FONTPROVIDER DLL link layout.
   Same bases and section set as ../featmgr/link_dll_featmgr.ld (code 0x400000,
   data 0x500000, so pack_multi accepts the ELF).  C++ static initialisers are
   DISCARDED: this port has no crt to run them and the PE2 image has no section
   to hold .init_array -- the same choice ../featmgr/link_dll_featmgr.ld and
   ../estor/link_dll_estor.ld make. */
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
