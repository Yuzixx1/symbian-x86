// pbe.h -- declarations-only substitute for the weakcrypto header.
//
// The genuine header ships in common/generic/security/weakcrypto/inc, which
// this workspace does not carry.  Only the interface ESTOR's UCRYPT sources
// use is reproduced: CPBEncryptionBase (the key object the encrypted streams
// and CSecureStore ask for encryptor/decryptor objects) and CPBEncryptSet
// (the serialised key-set base the store API passes by reference).  The
// implementing classes live in pbe.dll; this build never constructs a
// CPBEncryptSet, so the class stays abstract here.
#ifndef __PBE_H__
#define __PBE_H__

#include <e32base.h>
#include <pbencryptor.h>

/** Cipher algorithms.  Values matter only for the serialised form, which
UCRYPT externalises/internalises as a TCardinality. */
enum TPBECipher
	{
	EUnsupportedCipher = 0,
	EAes128Cbc,
	EInvalidCipher = 0x7fffffff
	};

/** Key-derivation functions (only reachable with SYMBIAN_PKCS12). */
enum TKdf
	{
	EKdfPkcs5 = 0,
	EKdfPkcs12 = 1
	};

/** Base class of all Password Based Encryption key objects (genuine
interface: UE_STRM.CPP calls NewEncryptLC/NewDecryptLC; UP_STOR.CPP calls
MaxCiphertextLength). */
class CPBEncryptionBase : public CBase
	{
public:
	virtual CPBEncryptor* NewEncryptLC() const =0;
	virtual CPBDecryptor* NewDecryptLC() const =0;
	virtual TInt MaxCiphertextLength(TInt aPlaintextLength) const =0;
	};

/** A set of Password Based Encryption keys (genuine interface as used by
estor: NewEncryptLC/NewDecryptLC via the base, MaxCiphertextLength).
Implemented by pbe.dll, which this tree does not carry. */
class CPBEncryptSet : public CPBEncryptionBase
	{
public:
	// CPBEncryptionBase
	virtual CPBEncryptor* NewEncryptLC() const =0;
	virtual CPBDecryptor* NewDecryptLC() const =0;
	virtual TInt MaxCiphertextLength(TInt aPlaintextLength) const =0;
	};

#endif // __PBE_H__
