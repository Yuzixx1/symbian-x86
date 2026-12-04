/* Link script for the genuine SG.DLL provider.
 *
 * Same layout as genuine/link_dll.ld (.text at 0x400000, .data at 0x500000,
 * which pack_multi.py checks), plus one deliberate difference: .init_array is
 * folded into .data and bracketed by __init_array_start/__init_array_end.
 *
 * sgdriver.cpp defines `XSgDriverPls gPls;` at namespace scope, and its
 * constructor is the image's only static initialiser:
 *     iError = iMutex.CreateLocal(); iOpenCount = 0; iDriver = NULL;
 * Every RSgDriver/RSgDrawable/RSgImage export starts by taking gPls.iMutex, so
 * the constructor has to run before the first export body.  variant/e32load.cpp
 * never runs a resident DLL's initialisers (ResidentLoad only relocates and
 * binds, e32load.cpp:755), so the generated export veneers in build_sg.py call
 * SgRunStaticConstructors() once, on the way in.  Without the fold the packer
 * would also reject .init_array as an extra allocated section
 * (pack_multi.py:68), exactly as genuine/ewsrv/link_ewsrv.ld notes.
 *
 * .genuine_exp (the export-directory pad) stays inside .text so its code
 * offset is inside the code region and below the PE2 IAT.
 */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) *(.genuine_exp) }
    . = 0x00500000;
    .data : {
        *(.data .data.*)
        __init_array_start = .;
        *(.init_array)
        __init_array_end = .;
    }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*) }
}
