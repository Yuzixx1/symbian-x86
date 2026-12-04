// PtiDefs.h, PtiEngine.h, PtiKeyMappings.h, ptiindicdefs.h -- PORT SUBSTITUTE
// (genuine/avkon/imports/inc).  The Pen Input TI (PTI) engine is not in this
// workspace's package set; AvKon's use is language/keymap queries in
// AknAppUi.cpp and aknutils.cpp.  One header carries the whole surface; the
// three other names re-include it.
#ifndef __AK_PTIDEFS_SUBSTITUTE_H__
#define __AK_PTIDEFS_SUBSTITUTE_H__

#include <e32base.h>
#include <e32des8.h>
#include <barsc.h>

typedef TUint TPtiKey;

enum TPtiTextCase
    {
    EPtiCaseLower = 0,
    EPtiCaseUpper,
    EPtiCaseFn,
    EPtiCaseFnLower,
    EPtiCaseFnUpper,
    EPtiCaseAddrBookNameCase
    };

class TPtiNumericKeyBinding
    {
public:
    TPtiKey iKey;
    TUint iChar;
    TPtiTextCase iCase;
    };

class MPtiEngine : public CBase
    {
public:
    virtual ~MPtiEngine();
    };

class MPtiKeyMappings : public MPtiEngine
    {
public:
    virtual ~MPtiKeyMappings();
    };

class MPtiLanguage : public MPtiEngine
    {
public:
    virtual MPtiKeyMappings* GetQwertyKeymappings() = 0;
    };

class CPtiCoreLanguage : public MPtiLanguage
    {
public:
    IMPORT_C MPtiKeyMappings* GetQwertyKeymappings();
    };

class CPtiQwertyKeyMappings : public MPtiKeyMappings
    {
public:
    IMPORT_C void GetDataForKey(TPtiKey aKey, TDes& aData,
                                TPtiTextCase aCase);
    };

class CPtiEngine : public CBase
    {
public:
    IMPORT_C static CPtiEngine* NewL();
    IMPORT_C static CPtiEngine* NewLC();
    IMPORT_C ~CPtiEngine();
    IMPORT_C void GetAvailableLanguagesL(RArray<TInt>& aLanguages);
    IMPORT_C void GetNumericModeKeysForQwertyL(TLanguage aLanguage,
                                               RArray<TPtiNumericKeyBinding>& aBindings);
    IMPORT_C MPtiLanguage* GetLanguage(TLanguage aLanguage);
    };

// e32lang.h in this EKA2 snapshot lacks the newer language codes and the PTI
// keyboard kinds; both are used as value comparisons only.
const TLanguage KLangHindiPhonetic = (TLanguage)74;

enum TPtiKeyboardType
    {
    EPtiKeyboard12Key = 0,
    EPtiKeyboardQwerty,
    EPtiKeyboardCustom,
    };

#endif // __AK_PTIDEFS_SUBSTITUTE_H__
