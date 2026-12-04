/* Link script for the LOCALFS.FSY image (genuine FAT32 file system).
   Same shape as genuine/efat32/link_dll_multi.ld: bases 0x400000/0x500000
   (what genuine/pack_multi.py requires), a zero-filled .genuine_exp pad inside
   .text holding the positional export directory, and .init_array/.ctors
   discarded because the port has no crt to run them (the file server runs
   genuine static constructors itself, and an FSY has none that matter). */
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
                  *(.init_array) *(.ctors) }
}
