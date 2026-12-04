/* link_caclient.ld -- per-module variant of genuine/link_dll.ld for
   CACLIENT.DLL.  Same bases and section set; additionally folds the static
   constructor array (.init_array) into .text between marker symbols so
   pack_multi.py sees no extra allocated section, and the _start entry stub
   runs the constructors before returning (Symbian DLL static-init
   semantics). */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start)
              . = ALIGN(4); __init_array_start = .;
              *(.init_array .init_array.*)
              . = ALIGN(4); __init_array_end = .;
              *(.text .text.*) *(.rodata .rodata.*) *(.genuine_exp) }
    . = 0x00500000;
    .data : { *(.data .data.*) }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*) }
}
