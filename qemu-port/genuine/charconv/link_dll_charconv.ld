/* CHARCONV DLL link script: same layout as genuine/etext/link_dll_etext.ld
   (code/data bases 0x400000/0x500000 so tools/elf2e32.py accepts the ELF),
   plus a discard for .init_array/.fini_array, which elf2e32.py rejects as an
   extra allocated section.  Verified safe: the genuine charconv sources'
   _GLOBAL__sub_I_* entries only zero-store .bss globals and the port runs no
   static initialisers (same reasoning as genuine/ewsrv/link_edisp.ld). */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) *(.genuine_exp) }
    . = 0x00500000;
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*)
                 *(.init_array) *(.fini_array) *(.ctors) *(.dtors) }
}
