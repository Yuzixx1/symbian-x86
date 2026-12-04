/* Genuine-source EXE E32: same regions as user/link.ld (elf2e32.py contract)
   plus the optional export pad used by tools/genuine_build.py --def. */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) *(.genuine_exp) }
    . = 0x00500000;
    .data : {
        *(.data .data.*)
        /* Fold .init_array into .data behind the start.S bounds (the shape
           genuine/wserv/link_wserv.ld established): the PE2 packer sees only
           .text/.data/.bss, and user/start.S runs the constructors before
           app_main -- no orphan allocated section, no silent zero statics. */
        __init_array_start = .;
        *(.init_array .init_array.*)
        __init_array_end = .;
    }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*)
        *(.fini_array) *(.ctors .dtors) }
}
