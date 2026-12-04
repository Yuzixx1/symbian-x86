/* Genuine CENTRALREPOSITORYSRV.EXE link layout.
   Same as ../link_server.ld (code 0x400000, data 0x500000) with the C++
   static initialiser array kept instead of discarded, exactly as genuine/
   ecom/link_exe_ecom.ld does: TServerResources::iOwnerIdLookUpTable
   (srvres.h) is a static RArray whose constructor is the only thing that
   sizes it, and with the array discarded the server reached the first
   repository open with it zeroed and took a #DE in EUSER
   RArrayBase::Grow() (idiv by the zero iEntrySize).  The array is folded
   into .data between marker symbols, so the PE2 packer still sees only
   .text/.data/.bss; imports/port_entry.cpp app_main runs the entries
   before E32Main.  .fini_array/.dtors stay discarded: nothing in this
   port runs destructors.  .genuine_exp is discarded too: the server
   exports nothing (cenrepsrv.mmp has no export .def). */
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
