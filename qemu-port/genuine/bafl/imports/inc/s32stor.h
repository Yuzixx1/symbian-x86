// s32stor.h -- SUBSTITUTE header for the SDK header of the same name, for the
// GENUINE BAFL.DLL build only (genuine/bafl/).  Declares CStreamDictionary
// and CDictionaryStore with the genuine signatures BACLIPB.CPP (CClipboard)
// calls; bodies are link-only stubs in ../estor_stub.cpp.  There is no stream
// store behind them, so every open/transfer leaves KErrNotSupported.
#ifndef __S32STOR_H_BAFL_STUB__
#define __S32STOR_H_BAFL_STUB__

#include <s32std.h>
#include <s32strm.h>

/** Maps a UID to the TStreamId of the stream that externalises it
	(ESTOR's CStreamDictionary, the root object of a clipboard store). */
class CStreamDictionary : public CBase
	{
public:
	IMPORT_C static CStreamDictionary* NewL();
	IMPORT_C static CStreamDictionary* NewLC();
	IMPORT_C ~CStreamDictionary();
	IMPORT_C void ExternalizeL(RWriteStream& aStream) const;
	IMPORT_C void InternalizeL(RReadStream& aStream);
	IMPORT_C void AssignL(TUid aUid,TStreamId aStream);
	IMPORT_C TStreamId At(TUid aUid) const;
	IMPORT_C void Remove(TUid aUid);
	IMPORT_C TBool IsNull() const;
private:
	CStreamDictionary();
	};

/** A store whose streams are named by UID (ESTOR's CDictionaryStore). */
class CDictionaryStore : public CStreamStore
	{
public:
	IMPORT_C TBool IsPresentL(TUid aUid) const;
	IMPORT_C void RemoveL(TUid aUid);
protected:
	IMPORT_C CDictionaryStore();
	IMPORT_C ~CDictionaryStore();
	};

#endif
