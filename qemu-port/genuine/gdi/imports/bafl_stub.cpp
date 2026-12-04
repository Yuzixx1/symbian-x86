// bafl_stub.cpp -- link-only stubs for BAFL (bautils/barsc/barsread) and the
// ESTOR dictionary stores, which the genuine GDI printing support links but
// which are absent from this tree.
//
// Every entry point leaves or reports "no file" instead of inventing locale or
// resource behaviour; that is the honest state of gdi.dll built without BAFL.
// See genuine/gdi/imports/inc/{bautils,barsc,barsread,estor}.h.
#include <e32std.h>
#include <e32base.h>
#include <f32file.h>
#include <estor.h>
#include <bautils.h>
#include <barsc.h>
#include <barsread.h>

// ---------------------------------------------------------------------------
// BAFL
// ---------------------------------------------------------------------------
TInt BaflUtils::NearestLanguageFile(const RFs&,TFileName&)
	{ User::Leave(KErrNotSupported); return KErrNone; }
TInt BaflUtils::NearestLanguageFile(RFs&,TFileName&,TBool)
	{ User::Leave(KErrNotSupported); return KErrNone; }
TBool BaflUtils::FileExists(const RFs&,const TDesC&)
	{ return EFalse; }

// ---------------------------------------------------------------------------
// RResourceFile
// ---------------------------------------------------------------------------
RResourceFile::RResourceFile() : iFs(0),iOffset(0) {}
void RResourceFile::OpenL(RFs&,const TDesC&) { User::Leave(KErrNotSupported); }
void RResourceFile::OpenL(RFs&,const TDesC&,TUint) { User::Leave(KErrNotSupported); }
void RResourceFile::Close() {}
TInt RResourceFile::Offset() const { return iOffset; }
HBufC8* RResourceFile::AllocReadL(TInt) { User::Leave(KErrNotSupported); return 0; }
HBufC8* RResourceFile::AllocReadLC(TInt) { User::Leave(KErrNotSupported); return 0; }
void RResourceFile::ReadL(TInt,TDes8&) { User::Leave(KErrNotSupported); }
TInt RResourceFile::OwnsResourceId(TInt) const { return KErrNotSupported; }

// ---------------------------------------------------------------------------
// TResourceReader
// ---------------------------------------------------------------------------
void TResourceReader::SetBuffer(const TDesC8*) { User::Leave(KErrNotSupported); }
TInt16 TResourceReader::ReadInt16() { User::Leave(KErrNotSupported); return 0; }
TUint16 TResourceReader::ReadUint16() { User::Leave(KErrNotSupported); return 0; }
TInt32 TResourceReader::ReadInt32() { User::Leave(KErrNotSupported); return 0; }
TUint32 TResourceReader::ReadUint32() { User::Leave(KErrNotSupported); return 0; }
TPtrC TResourceReader::ReadTPtrC() { User::Leave(KErrNotSupported); return TPtrC(); }
TPtrC8 TResourceReader::ReadTPtrC8() { User::Leave(KErrNotSupported); return TPtrC8(); }
void TResourceReader::ReadL(TDes&) { User::Leave(KErrNotSupported); }

// ---------------------------------------------------------------------------
// ESTOR dictionary stores
// ---------------------------------------------------------------------------
TBool CDictionaryStore::IsPresentL(TUid) const { User::Leave(KErrNotSupported); return EFalse; }
void CDictionaryStore::RemoveL(TUid) { User::Leave(KErrNotSupported); }
void CDictionaryStore::CommitL() { User::Leave(KErrNotSupported); }
TStreamId CDictionaryStore::AtL(TUid) const { User::Leave(KErrNotSupported); return TStreamId(); }

CDictionaryFileStore* CDictionaryFileStore::NewLC(RFs&,const TDesC&,TUid)
	{ User::Leave(KErrNotSupported); return 0; }
CDictionaryFileStore* CDictionaryFileStore::NewL(RFs&,const TDesC&,TUid)
	{ User::Leave(KErrNotSupported); return 0; }
CDictionaryFileStore* CDictionaryFileStore::SystemLC(RFs&)
	{ User::Leave(KErrNotSupported); return 0; }
CDictionaryFileStore* CDictionaryFileStore::SystemL(RFs&)
	{ User::Leave(KErrNotSupported); return 0; }

void RDictionaryReadStream::OpenLC(const CDictionaryStore&,TUid) { User::Leave(KErrNotSupported); }
void RDictionaryReadStream::OpenL(const CDictionaryStore&,TUid) { User::Leave(KErrNotSupported); }
void RDictionaryWriteStream::AssignLC(const CDictionaryStore&,TUid) { User::Leave(KErrNotSupported); }
void RDictionaryWriteStream::AssignL(const CDictionaryStore&,TUid) { User::Leave(KErrNotSupported); }
void RDictionaryWriteStream::CommitL() { User::Leave(KErrNotSupported); }
