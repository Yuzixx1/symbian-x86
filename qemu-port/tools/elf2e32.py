#!/usr/bin/env python3
"""Pack a freestanding, statically linked ELF32/i386 into a relocatable E32.

Link with user/link.ld and ld --emit-relocs. Supports R_386_32 and
same-region R_386_PC32; rejects everything else rather than losing fixups.
No host dependencies beyond Python. This is a port build pipeline, not
an implementation of the Symbian SDK's general elf2e32 utility.
"""
import argparse
import struct
from pathlib import Path
from mke32 import build_args_e32, crc32_symbian, KImageCrcInitialiser


IAT_OFF = 0x8000          # textSize: IAT slot lives at codeBase+IAT_OFF (0x408000)
K_IMAGE_HDR_FMT_V = 0x02000000
K_IMAGE_IMP_FMT_PE2 = 0x20000000
EUSER_PE2_DLL = b'euser{000a0000}[100039e5].dll\0'
CODE_BASE = 0x400000
K_MAX_IMPORT_DLLS = 25    # variant/qemu_variant.h KE32MaxImportDlls (AVKON binds 25: EUSER + 24 resident providers, PHASE-14)
K_MAX_IMPORT_SLOTS = 2048 # variant/qemu_variant.h KE32MaxImportSlots


def pe2_dll_name(key):
    """Spell a provider name the way a PE2 import block records it.

    EUSER keeps the genuine petran spelling byte for byte; every other
    provider uses "<key>.dll".  The loader only needs the leading token
    before '.'/'{'/'[' to match a resident DLL, so no UID tristring is
    invented here.
    """
    key = key.lower()
    if key == 'euser':
        return EUSER_PE2_DLL
    return key.encode() + b'.dll\0'


def parse_imports(spec):
    """'euser:915,1547;gdi:12' -> [('euser', [915, 1547]), ('gdi', [12])]."""
    blocks = []
    keys = set()
    for part in spec.split(';'):
        part = part.strip()
        if not part:
            continue
        if ':' not in part:
            raise ValueError(f'import block {part!r} is not KEY:ORD[,ORD...]')
        key, rest = part.split(':', 1)
        key = key.strip().lower()
        if not key or len(key) > 12 or not key.replace('_', '').isalnum():
            raise ValueError(f'bad provider key {key!r}')
        if key in keys:
            raise ValueError(f'provider {key!r} named twice; merge its ordinals')
        keys.add(key)
        ordinals = [int(x, 0) for x in rest.replace(',', ' ').split()]
        if not ordinals:
            raise ValueError(f'provider {key!r} lists no ordinals')
        for ordinal in ordinals:
            if not 1 <= ordinal <= 65535:
                raise ValueError(f'ordinal {ordinal} outside 1..65535')
        blocks.append((key, ordinals))
    if not blocks:
        raise ValueError('no import blocks given')
    if len(blocks) > K_MAX_IMPORT_DLLS:
        raise ValueError(f'{len(blocks)} providers; at most {K_MAX_IMPORT_DLLS}')
    if sum(len(o) for _, o in blocks) > K_MAX_IMPORT_SLOTS:
        raise ValueError(f'more than {K_MAX_IMPORT_SLOTS} import slots')
    return blocks


def build_import_section(blocks):
    """PE2 import section for [(provider key, ordinals), ...].

    Layout (port convention, shared with genuine/pack_multi.py,
    tools/e32read.py and variant/e32load.cpp):

        [0:4]              payload size, excluding this word
        [4 + 8*i]          E32ImportBlock {name offset, count} per provider
        [4 + 8*n]          NUL-terminated provider names, 4-byte padded

    A name offset counts from the section start (the size word), so the first
    name of a one-block section sits at 12 exactly as genuine petran images do.
    PE2 blocks carry no import list: the IAT at textSize holds the ordinals.
    """
    headers = 8 * len(blocks)
    names = bytearray()
    offsets = []
    for key, _ in blocks:
        offsets.append(4 + headers + len(names))
        names += pe2_dll_name(key)
        names += b'\x00' * (-len(names) % 4)
    body = b''.join(struct.pack('<Ii', offset, len(ords))
                    for offset, (_, ords) in zip(offsets, blocks))
    return struct.pack('<I', headers + len(names)) + body + bytes(names)


def pe2_import_blocks(euser_import_ord=0, imports=None):
    """Resolve the legacy single-ordinal form and the multi-provider form."""
    if imports and euser_import_ord:
        raise ValueError('--euser-import and --imports are exclusive')
    if imports:
        return parse_imports(imports)
    if euser_import_ord:
        return [('euser', [euser_import_ord])]
    return []


def pack(blob, euser_import_ord=0, iat_off=IAT_OFF, imports=None):
    blocks = pe2_import_blocks(euser_import_ord, imports)
    slots = [ordinal for _, ords in blocks for ordinal in ords]
    iat_end = iat_off + 4 * len(slots)
    if blob[:7] != b'\x7fELF\x01\x01\x01':
        raise ValueError('expected little-endian ELF32')
    hdr = struct.unpack_from('<HHIIIIIHHHHHH', blob, 16)
    kind, machine, _, entry, _, shoff, _, _, _, _, shsize, shnum, shstr = hdr
    if kind != 2 or machine != 3 or shsize != 40:
        raise ValueError('expected linked i386 ELF with section headers')
    sections = [struct.unpack_from('<10I', blob, shoff + i * 40) for i in range(shnum)]

    def contents(s):
        data = blob[s[4]:s[4] + s[5]]
        if len(data) != s[5]:
            raise ValueError('truncated section')
        return data

    names = contents(sections[shstr])
    named = {names[s[0]:].split(b'\0', 1)[0].decode(): (i, s)
             for i, s in enumerate(sections)}
    ti, text = named['.text']
    di, data = named.get('.data', (-1, (0, 1, 3, 0x500000, 0, 0, 0, 0, 1, 0)))
    bi, bss = named.get('.bss', (-1, (0, 8, 3, data[3] + data[5], 0, 0, 0, 0, 1, 0)))
    if text[3] != 0x400000 or data[3] != 0x500000 or not text[3] <= entry < text[3] + text[5]:
        raise ValueError('unexpected linked bases or entry point')
    for i, s in enumerate(sections):
        if s[2] & 2 and s[5] and i not in (ti, di, bi):
            raise ValueError('unsupported allocated section')
    # Include linker alignment padding between initialized data and BSS.
    bss_size = max(0, bss[3] + bss[5] - (data[3] + data[5])) if bss[5] else 0
    regions = {ti: 1, di: 2, bi: 2}
    relocations = {ti: [], di: []}
    for s in sections:
        if s[1] != 9 or s[7] not in relocations:
            continue
        target = sections[s[7]]
        symbols = contents(sections[s[6]])
        raw = contents(s)
        if len(raw) % 8:
            raise ValueError('malformed ELF relocation section')
        for pos in range(0, len(raw), 8):
            address, info = struct.unpack_from('<II', raw, pos)
            symbol = struct.unpack_from('<IIIBBH', symbols, (info >> 8) * 16)
            region = regions.get(symbol[5])
            typ = info & 255
            offset = address - target[3]
            if not 0 <= offset <= target[5] - 4:
                raise ValueError('relocation outside target section')
            if blocks and symbol[5] == 0xfff1:  # SHN_ABS: PE2 IAT slot
                addr = symbol[1] - CODE_BASE
                if typ != 1 or not (iat_off <= addr < iat_end) or addr & 3:
                    raise ValueError(f'unsupported absolute relocation at {addr:#x} '
                                     f'(IAT is {iat_off:#x}..{iat_end:#x})')
                relocations[s[7]].append((offset, 1))  # TEXT-region fixup
                continue
            if typ == 2 and region == regions[s[7]]:
                continue  # PC-relative references within one allocation survive.
            if typ != 1 or region is None:
                raise ValueError(f'unsupported relocation type/target: {typ}/{symbol[5]}')
            relocations[s[7]].append((offset, region))

    def reloc_section(entries):
        if not entries:
            return b''
        pages = {}
        for offset, region in sorted(entries):
            pages.setdefault(offset & ~4095, []).append((region << 12) | (offset & 4095))
        body = bytearray()
        for page, words in pages.items():
            if len(words) & 1:
                words.append(0)
            body += struct.pack('<II', page, 8 + len(words) * 2)
            body += struct.pack('<' + 'H' * len(words), *words)
        return struct.pack('<II', 8 + len(body), len(entries)) + body

    header = bytearray(build_args_e32(0x10000001, 0x10000002, 0x10000002)[:156])
    code = contents(text)
    if blocks:
        if len(code) > iat_off:
            raise ValueError(f'code {len(code)} exceeds IAT offset {iat_off:#x}')
        code = bytearray(code)
        code.extend(b'\x00' * (iat_end - len(code)))
        for k, ordinal in enumerate(slots):
            struct.pack_into('<I', code, iat_off + 4 * k, ordinal)  # PE2 IAT
        code = bytes(code)
    initialized = contents(data) if data[5] else b''
    cr = reloc_section(relocations[ti])
    dr = reloc_section(relocations[di])
    data_off = 156 + len(code)
    cr_off = data_off + len(initialized)
    dr_off = cr_off + len(cr)
    imp_off = dr_off + len(dr) if blocks else 0
    imp = b''
    struct.pack_into('<6I', header, 48, len(code), len(initialized), 4096, 1048576, 8192, bss_size)
    struct.pack_into('<I', header, 72, entry - text[3])
    struct.pack_into('<I', header, 84, 0)  # no DLL dependencies by default
    if blocks:
        imp = build_import_section(blocks)
        struct.pack_into('<I', header, 44, K_IMAGE_HDR_FMT_V | K_IMAGE_IMP_FMT_PE2)
        struct.pack_into('<I', header, 84, len(blocks))  # DLL dependency count
    struct.pack_into('<I', header, 96, iat_off if blocks else len(code))
    struct.pack_into('<5I', header, 100, 156, data_off if initialized else 0,
                     imp_off, cr_off if cr else 0, dr_off if dr else 0)
    struct.pack_into('<I', header, 20, KImageCrcInitialiser)
    struct.pack_into('<I', header, 20, crc32_symbian(header))
    return bytes(header) + code + initialized + cr + dr + imp


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input')
    parser.add_argument('output')
    parser.add_argument('--euser-import', type=int, default=0, metavar='ORD',
                        help='emit a PE2 EUSER.DLL import for this 1-based ordinal')
    parser.add_argument('--imports', metavar='KEY:ORD[,ORD...][;...]', default=None,
                        help='PE2 imports from several providers in IAT order, e.g. '
                             '"euser:915,1547;gdi:12": slot k holds its own 1-based '
                             'ordinal and the loader binds it from that provider. '
                             'Slots start at --iat-off (4 bytes each).')
    parser.add_argument('--iat-off', type=lambda s: int(s, 0), default=IAT_OFF, metavar='OFF',
                        help='byte offset of the PE2 IAT slot inside the code region '
                             '(default 0x8000; larger for big images like DOOM)')
    args = parser.parse_args()
    try:
        result = pack(Path(args.input).read_bytes(), args.euser_import, args.iat_off,
                      args.imports)
    except (ValueError, KeyError, IndexError, struct.error) as error:
        parser.error(str(error))
    Path(args.output).write_bytes(result)
    print(f'wrote {args.output} ({len(result)} bytes)')


if __name__ == '__main__':
    main()
