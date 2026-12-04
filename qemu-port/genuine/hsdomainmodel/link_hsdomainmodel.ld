/* Genuine hsdomainmodel/hsutils DLL link layout: code 0x400000, data
 * 0x500000 (pack_multi requires these bases).  C++ static initialisers from
 * the substitute Qt headers are DISCARDED: the port kernel runs no crt and
 * the PE2 image has no section to hold them (same choice as the homescreen
 * and uikon chunk link scripts). */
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
