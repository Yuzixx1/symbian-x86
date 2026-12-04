// pbencryptor.h -- declarations-only substitute for the weakcrypto header.
//
// The genuine header ships in common/generic/security/weakcrypto/inc, which
// this workspace does not carry.  ESTOR's UCRYPT sources use these two
// interfaces only through their virtual functions (TEncryptFilter/
// TDecryptFilter call Process/ProcessFinalL; CSecureStore::NewL asks
// CPBEncryptSet for NewEncryptLC/NewDecryptLC objects), so the declarations
// below reproduce the genuine interface.  The implementing objects live in
// pbe.dll; this build never constructs one, so member layout beyond the
// vtable is irrelevant here.
#ifndef __PBENCRYPTOR_H__
#define __PBENCRYPTOR_H__

#include <e32base.h>

/** Password Based Encryption - encryption interface (genuine pbe.h interface). */
class CPBEncryptor
	{
public:
	virtual void Process(const TDesC8& aPlain, TDes8& aCipher) =0;
	virtual void ProcessFinalL(const TDesC8& aPlain, TDes8& aCipher) =0;
	virtual TInt MaxOutputLength(TInt aMaxPlainTextLength) const =0;
	virtual TInt MaxFinalOutputLength(TInt aMaxPlainTextLength) const =0;
	virtual ~CPBEncryptor() {}
	};

/** Password Based Encryption - decryption interface (genuine pbe.h interface). */
class CPBDecryptor
	{
public:
	virtual void Process(const TDesC8& aCipher, TDes8& aPlain) =0;
	virtual TInt MaxOutputLength(TInt aMaxCipherTextLength) const =0;
	virtual ~CPBDecryptor() {}
	};

#endif // __PBENCRYPTOR_H__
