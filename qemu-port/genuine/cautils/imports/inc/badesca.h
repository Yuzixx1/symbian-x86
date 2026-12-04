// badesca.h -- PORT GLUE, not upstream source.
//
// Descriptor arrays (BAFL): the tree ships no badesca.h and no bafll.dll, but
// the genuine CONE/UIKON sources use these classes in resource readers, task
// lists and file lists.  Declarations only, shaped after the published 9.x API;
// bodies come from the build's link stubs (genuine/uikon/build_uikon.py), so a
// stub array is structurally valid but stores nothing until BAFL is ported.
#ifndef __BADESCA_H_STUB__
#define __BADESCA_H_STUB__

#include <e32std.h>
#include <e32base.h>

class RReadStream;
class RWriteStream;

/** Descriptor array interface used by list boxes (BAFL). */
class MDesCArray
	{
public:
	virtual TInt MdcaCount() const = 0;
	virtual TPtrC MdcaPoint(TInt aIndex) const = 0;
	};

class MDesC16Array
	{
public:
	virtual TInt MdcaCount() const = 0;
	virtual TPtrC16 MdcaPoint(TInt aIndex) const = 0;
	};

class MDesC8Array
	{
public:
	virtual TInt MdcaCount() const = 0;
	virtual TPtrC8 MdcaPoint(TInt aIndex) const = 0;
	};

class CDesC16Array : public CBase, public MDesC16Array
	{
public:
	IMPORT_C void AppendL(const TDesC16& aPtr);
	IMPORT_C void AppendL(const CDesC16Array& aArray);
	IMPORT_C void InsertL(TInt aIndex, const TDesC16& aPtr);
	IMPORT_C void Delete(TInt aIndex);
	IMPORT_C void Delete(TInt aIndex, TInt aCount);
	IMPORT_C void Reset();
	IMPORT_C void AssignL(const CDesC16Array* aArray);
	IMPORT_C void CopyL(const CDesC16Array& aArray);
	IMPORT_C TInt Count() const;
	IMPORT_C TInt Find(const TDesC16& aPtr, TInt& aIndex) const;
	IMPORT_C TInt FindIsq(const TDesC16& aPtr, TInt& aIndex) const;
	IMPORT_C void Sort(TBool aIgnoreCase = ETrue);
	IMPORT_C void ExternalizeL(RWriteStream& aStream) const;
	IMPORT_C void InternalizeL(RReadStream& aStream);
	// MDesC16Array
	IMPORT_C TInt MdcaCount() const;
	IMPORT_C TPtrC16 MdcaPoint(TInt aIndex) const;
protected:
	CDesC16Array();
	};

class CDesC16ArrayFlat : public CDesC16Array
	{
public:
	IMPORT_C static CDesC16ArrayFlat* NewL(TInt aGranularity);
	IMPORT_C static CDesC16ArrayFlat* NewLC(TInt aGranularity);
	IMPORT_C explicit CDesC16ArrayFlat(TInt aGranularity);
	};

class CDesC16ArraySeg : public CDesC16Array
	{
public:
	IMPORT_C static CDesC16ArraySeg* NewL(TInt aGranularity);
	IMPORT_C static CDesC16ArraySeg* NewLC(TInt aGranularity);
	IMPORT_C explicit CDesC16ArraySeg(TInt aGranularity);
	};

class CDesC8Array : public CBase, public MDesC8Array
	{
public:
	IMPORT_C void AppendL(const TDesC8& aPtr);
	IMPORT_C void InsertL(TInt aIndex, const TDesC8& aPtr);
	IMPORT_C void Delete(TInt aIndex);
	IMPORT_C void Reset();
	IMPORT_C TInt Count() const;
	IMPORT_C TInt Find(const TDesC8& aPtr, TInt& aIndex) const;
	IMPORT_C TInt MdcaCount() const;
	IMPORT_C TPtrC8 MdcaPoint(TInt aIndex) const;
protected:
	CDesC8Array();
	};

class CDesC8ArrayFlat : public CDesC8Array
	{
public:
	IMPORT_C static CDesC8ArrayFlat* NewL(TInt aGranularity);
	IMPORT_C static CDesC8ArrayFlat* NewLC(TInt aGranularity);
	IMPORT_C explicit CDesC8ArrayFlat(TInt aGranularity);
	};

// In a UNICODE build the reference SDK makes the CDesC16* classes and the
// plain CDesC* ones the same type; the genuine sources rely on that by passing
// CDesC16ArrayFlat* where CDesCArrayFlat* is expected.
typedef CDesC16Array CDesCArray;
typedef CDesC16ArrayFlat CDesCArrayFlat;
typedef CDesC16ArraySeg CDesCArraySeg;

#endif // __BADESCA_H_STUB__
