/* Genuine ECOMSERVER.E32 link layout.
   Same as ../link_exe.ld (the loader-visible EXE layout: code 0x400000, data
   0x500000) with the export pad kept out -- an ecomserver image exports nothing
   -- and the C++ static initialiser array now kept instead of discarded:
   RDowngradePath::iCurrentLanguage is a static object whose constructor is the
   only thing that sizes its RArray, and with the array discarded the server
   reached it zeroed and took a #DE in EUSER RArrayBase::Grow() (idiv by the
   zero iEntrySize).  The array is folded into .data between marker symbols,
   the same shape ../ewsrv/link_ewsrv.ld and ../wserv/link_wserv.ld use, so the
   PE2 packer still sees only .text/.data/.bss; port_entry.cpp app_main runs the
   entries before E32Main.  .fini_array/.dtors stay discarded: nothing in this
   port runs destructors. */
OUTPUT_FORMAT(elf32-i386)
ENTRY(_start)
SECTIONS
{
    . = 0x00400000;
    .text : { *(.text.start) *(.text .text.*) *(.rodata .rodata.*) }
    . = 0x00500000;
    .data : {
        *(.data .data.*)
        . = ALIGN(4);
        __init_array_start = .;
        *(.init_array .init_array.*)
        *(.ctors .ctors.*)
        . = ALIGN(4);
        __init_array_end = .;
    }
    .bss : { *(.bss .bss.*) *(COMMON) }
    /DISCARD/ : {
        *(.comment) *(.note*) *(.eh_frame*) *(.gcc_except_table*)
        *(.fini_array) *(.dtors) *(.genuine_exp)
    }
}
