# Genuine ESTOR.DLL -- stream store (persistentstorage/store)

ESTOR.DLL built from the **unmodified** sources named by the real MMP
`upstream-symbian/oss.FCL.sf.os.persistentdata/persistentstorage/store/BMAKE/
ESTOR.MMP` (read-only; nothing here writes to upstream-symbian/ or
kernelhwsrv/): UBTREE, UCONT, UCRYPT, UFILE, ULIB, UMEM, UPAGE, USTOR (incl.
UT_Iter.cpp), USTRM -- 50 genuine C++ files, ~15k lines.

```
python3 genuine/estor/build_estor.py            # -> genuine/build/ESTOR.DLL
python3 tools/r1_genuine_estor_test.py          # build + verify, no QEMU
python3 tools/r1_genuine_estor_test.py --no-build
```

Image facts (validated by the test, exit 0):

* PE2 E32, 70,976 bytes; UID 0x1000008D/0x10003B0D (the MMP's), KImageDll.
* **771 export slots**, positional against `eabi/estor3.def`: slot n-1 holds
  the linked address of the def line n symbol -- 771/771 verified.  This is
  the ordinal contract the later coordinated chunk (replacing the estor stubs
  in genuine/gdi, genuine/fbs, genuine/ecom, genuine/aplist and
  genuine/fonts/fntstr) will bind against.
* 117 PE2 import slots via two providers: EUSER x93 (genuine
  `kernelhwsrv/kernel/eka/bx86gcc/euseru.def`), EFSRV x24
  (`kernelhwsrv/userlibandfileserver/fileserver/eabi/efsrvu.def`).
* **Zero link stubs**: every symbol the store sources reference resolves to
  genuine code in the image or a provider import.
* 59 trapped slots (push ordinal; int3): 39 non-ABSENT `_ZTI` typeinfo exports
  + 20 ABSENT def entries.  The freestanding `-fno-rtti` pipeline cannot emit
  typeinfo (its vtables need libstdc++'s `__class_type_info`); ABSENT entries
  are absent from the genuine reference DLL too.  No other slot traps.

## What is port glue

Everything is genuine source except (all under `imports/`, per chunk rules):

* `imports/inc/pbe.h`, `pbedata.h`, `pbencryptor.h` -- declarations-only
  substitutes for the weakcrypto headers, which this workspace does not carry.
  The three classes estor itself implements (CPBAuthData, CPBEncryptParms,
  CPBEncryptionData -- the HPRE-5TDFK2 duplication noted in UE_STRM.CPP) are
  declared there with the members UE_STRM.CPP defines.  pbe.dll-only
  interfaces (CPBEncryptor/CPBDecryptor, CPBEncryptSet) stay abstract: this
  build never constructs a cipher object.
* `imports/estor_shims.cpp` -- `operator delete`/`delete[]` forwarding to
  `User::Free` (EUSER's global delete is not in the genuine bx86gcc def), and
  the three pbe.dll-shaped `CPBEncryptParms` virtuals, which leave
  KErrNotSupported rather than hand back a NULL cipher.

## Define-set deltas vs tools/genuine_build.py

* `_FOFF(c,f)=((TInt)&((c*)0)->f)` -- the genuine address-of form, not
  `__builtin_offsetof`: `UBTREE/UB_INL.CPP:200` indexes `iKey[Align4(aSize)]`
  inside `_FOFF` with a runtime value, which `__builtin_offsetof` rejects
  ("call to non-constexpr function").  Everything else is the proven set.
* A casefold include tree (`inc/store/`, generated symlinks) reconstructs the
  epoc32/include behaviour for the store's UPPERCASE headers included with
  lowercase angle brackets (`<s32std.h>`).
* The store's own `INC/` supplies the genuine s32*.h/u32*.h headers; there are
  no substitute s32 headers in this chunk, unlike gdi/fbs/ecom whose
  `imports/inc/s32*.h` shadows these -- those are retired by the later
  coordinated chunk, not here.
