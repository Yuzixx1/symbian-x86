// pbedata.h -- declarations-only substitute for the weakcrypto header.
//
// The genuine header ships in common/generic/security/weakcrypto/inc, which
// this workspace does not carry.  Unlike CPBEncryptSet, the three classes
// here ARE implemented inside ESTOR itself (UCRYPT/UE_STRM.CPP, the
// HPRE-5TDFK2 duplication noted there), so the declarations below give the
// members those definitions and the estor3.def exports
// (NewL/NewLC/ExternalizeL + vtable) need.  Member layout is internal to
// this build: no other component in this tree touches these objects.
#ifndef __PBEDATA_H__
#define __PBEDATA_H__

#include <pbe.h>
#include <s32std.h>

/** Password Based Encryption parameters: cipher choice, salt, iteration
count and initialisation vector.  Serialised by UCRYPT. */
class CPBEncryptParms : public CPBEncryptionBase
	{
public:
#ifdef PBEDATA_NO_EXPORTED_CONSTRUCTORS
	CPBEncryptParms();
	~CPBEncryptParms();
#else
	IMPORT_C CPBEncryptParms();
	IMPORT_C ~CPBEncryptParms();
#endif
	static CPBEncryptParms* NewL(RReadStream& aStream);
	static CPBEncryptParms* NewLC(RReadStream& aStream);
	void ExternalizeL(RWriteStream& aStream) const;
	//
	// CPBEncryptionBase (pbe.dll implements these; never called in this build)
	CPBEncryptor* NewEncryptLC() const;
	CPBDecryptor* NewDecryptLC() const;
	TInt MaxCiphertextLength(TInt aPlaintextLength) const;
private:
	void ConstructL(RReadStream& aStream);
private:
	TPBECipher iCipher;
	HBufC8* iSalt;
	TInt iIterations;
	HBufC8* iIV;
	};

/** Authentication data derived from a password (stored auth key, salt,
iteration count).  Serialised by UCRYPT. */
class CPBAuthData : public CBase
	{
public:
	CPBAuthData();
	~CPBAuthData();
	//
	static CPBAuthData* NewL(RReadStream& aStream);
	static CPBAuthData* NewLC(RReadStream& aStream);
	void ExternalizeL(RWriteStream& aStream) const;
private:
	void ConstructL(RReadStream& aStream);
private:
	HBufC8* iAuthKey;
	HBufC8* iSalt;
	TInt iIterations;
	};

/** The complete Password Based Encryption payload: authentication data plus
parameters.  Serialised by UCRYPT. */
class CPBEncryptionData : public CBase
	{
public:
	CPBEncryptionData();
	~CPBEncryptionData();
	//
	static CPBEncryptionData* NewL(RReadStream& aStream);
	static CPBEncryptionData* NewLC(RReadStream& aStream);
	void ExternalizeL(RWriteStream& aStream) const;
private:
	void ConstructL(RReadStream& aStream);
private:
	CPBAuthData* iAuth;
	CPBEncryptParms* iParms;
	};

#endif // __PBEDATA_H__
