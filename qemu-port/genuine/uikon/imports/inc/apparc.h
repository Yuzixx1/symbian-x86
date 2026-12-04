// apparc.h -- PORT GLUE, not upstream source.
//
// APPARC (application architecture) base classes.  A genuine APPARC.DLL is
// resident in genuine/build/ (tools/r1_genuine_appfw_test.py builds it from
// the unmodified upstream sources in
// upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture), and
// EIKCORE's CEikDocument/CEikProcess derive from these classes, so the
// declarations here must be ABI-identical to the genuine ones: CApaDocument
// and CApaProcess below are the genuine class definitions from
// upstream-symbian/oss.FCL.sf.mw.appsupport/appfw/apparchitecture/inc/
// apadoc.h / apaproc.h, verbatim (same virtual order, same member layout).
// APPARC.DLL dispatches document/process virtuals at the genuine slots and
// its CApaDocument ctor initialises members at the genuine offsets, so a
// stand-in layout makes EIKCORE's objects wild-jump (KERN-EXEC 3).
// MSaveObserver is port glue: the workspace's e32std.h does not carry it and
// genuine EIKDOC.H derives CEikDocument from it; the minimal shape below is
// the same one genuine/eikctl's prefix header declares.
#ifndef __APPARC_H_STUB__
#define __APPARC_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>
#include <gdi.h>	// class CPicture::TDetach
#include <apadef.h>
#include <apaid.h>
#include <apaidpartner.h>
#include <apasvst.h>
#include <apfdef.h>
#include <s32file.h>
#include <s32std.h>

class CApaProcess;
class CApaApplication;
class CDictionaryStore;
class CStreamDictionary;
class CApaDocument;
class CApaWindowGroupName;
class CApaCommandLine;
class CFileStore;
class CStreamStore;
class CStreamDictionary;
class TApaAppIdentifier;
class RReadStream;
class RWriteStream;
class MApaEmbeddedDocObserver;
class RApaApplication;
class CIdle;
class CApaParentProcessMonitor;
class MSaveObserver
	{
public:
	enum TSaveType
		{
		ESave = 0,
		EAutoSave,
		EExitSave,
		};

	virtual void SaveL(MSaveObserver::TSaveType aSaveType) = 0;
	};

/** A GUI application's document (APPARC). */

class CApaDocument : public CBase
// base class for documents; allows insertion of glass doors.
// Genuine apadoc.h definition, verbatim (same virtual order, same members).
	{
public:
	class TCapability
	/** CApaDocument capabilities.*/
		{
	public:
		IMPORT_C TCapability();
		inline TBool CanDrawGlass()const;
		inline TBool CanPrint()const;
		inline void SetCanDrawGlass();
		inline void SetCanPrint();
	private:
		enum {
			ECanDrawGlass	=0x01,
			ECanPrint		=0x02
			};
	private:
		TUint iCapability;
		TInt TCapability_Reserved1;
		};
public:
	// document instantiation functions
	virtual void NewDocumentL()=0; // builds a new embedded or main document without loading from a store (may create the content from eg code or a template file).
	virtual CFileStore* CreateFileStoreLC(RFs& aFs,const TDesC& aFileName)=0; // creates a file for a document and stores itself to that store (store should be put on cleanup stack).

	// interaction functions
	IMPORT_C virtual CPicture* GlassPictureL(); // Does nothing by default, override to return handle to glass picture.
	virtual void EditL(MApaEmbeddedDocObserver* aContainer,TBool aReadOnly=EFalse)=0; // Edit the document in the context of the container's environment. If aContainer is null, edit as the main document
	virtual void PrintL(const CStreamStore& aSourceStore) = 0; // default print parameters, assume print context supplied by environment
	//
	// persistence functions
	virtual void SaveL() = 0; // save the doc to the file in the custody of iAppProcess. This fn should be called by any "Save" menu option. store->Commit() should be called within it.
	virtual void StoreL(CStreamStore& aStore,CStreamDictionary& aStreamDic) const = 0; // store to aStore, lodging the headstream in aStreamDic
	virtual void RestoreL(const CStreamStore& aStore, const CStreamDictionary& aStreamDic) = 0; // restore from aStore using aStreamDic
	virtual void DetachFromStoreL(CPicture::TDetach aDegree=CPicture::EDetachFull) {} // supply an implementation if you support deferred loading or embedding

	IMPORT_C virtual void ExternalizeL(RWriteStream& aStream) const;
	//
	// enquiry functions
	virtual TBool IsEmpty() const = 0; // return ETrue if the document is empty
	IMPORT_C virtual void ValidatePasswordL() const; // return EFalse if there *is* a password *and* the user doesn't get it right, ETrue otherwise (ie they get it right or there isn't one). Returns ETrue by default
	IMPORT_C virtual TCapability Capability() const; // returns "cant do anything" by default
	inline CApaApplication* Application() const;
	inline CApaProcess* Process() const;
	virtual TBool HasChanged()const = 0;
	//
	IMPORT_C virtual ~CApaDocument();
protected:
	IMPORT_C CApaDocument();
	IMPORT_C CApaDocument(CApaApplication& aApp,CApaProcess& aProcess);
private:
	IMPORT_C virtual void OpenFileL(CFileStore*& aFileStore, RFile& aFile); // was previously Reserved_1
	// Reserved virtual functions...
	IMPORT_C virtual void Reserved_2();
protected:
	MApaEmbeddedDocObserver* iContainer; // null unless this is an embedded object currently being edited
private:
	CApaApplication* iApplication; // the doc's associated application
	CApaProcess* iApaProcess;
	TInt iSpare;
	};

// inlines //
inline CApaApplication* CApaDocument::Application() const
	{ return iApplication; }

inline CApaProcess* CApaDocument::Process()const
	{ return iApaProcess; }

inline TBool CApaDocument::TCapability::CanDrawGlass()const
	{ return iCapability&ECanDrawGlass; }

inline TBool CApaDocument::TCapability::CanPrint()const
	{ return iCapability&ECanPrint; }

inline void CApaDocument::TCapability::SetCanDrawGlass()
	{ iCapability = iCapability|ECanDrawGlass; }

inline void CApaDocument::TCapability::SetCanPrint()
	{ iCapability = iCapability|ECanPrint; }

/** The application object loaded from an application DLL (APPARC). */
class CApaApplication : public CBase
// base class for applications; allows creation of documents & file stores + display of app icon and name.
	{
public:
	/** Completes construction of this application object.

	The function is called after an instance of a derived class has been successfully
	created using the ordinal 1 function of the application DLL.

	After calling this function, an application can create document objects.

	An implementation of this function is supplied by the UI framework.

	@see CEikApplication */
	virtual void PreDocConstructL() = 0; // call once before creating document

	/** Creates a document object.

	The function is called by the application process when a new document is required.
	The application process adds the new document to its list of documents.

	An implementation of this function is supplied by the UI framework.

	@param aProcess A pointer to the process associated with the application.
	@return A pointer to the newly created document.
	@see CApaProcess::AddNewDocumentL() */
	virtual CApaDocument* CreateDocumentL(CApaProcess* aProcess) = 0;

	/** Gets the application specific UID.

	The UID is used to differentiate between UI applications.

	An implementation of this function must be supplied by the UI application.

	@return The application specific UID. */
	virtual TUid AppDllUid() const = 0;
public: // utility functions
	IMPORT_C static TInt GenerateFileName(RFs& aFs, TFileName& aRootName);
	IMPORT_C CDictionaryStore* OpenIniFileL(RFs& aFs) const;

	/** Opens the .ini file associated with the application, constructs the dictionary
	store object, returns a pointer to it and puts the pointer onto the cleanupstack.

	The .ini file must be created, if it does not already exist.

	An implementation of this function is supplied by the UI framework.

	@param aFs Handle to a file server session
	@return A pointer to the dictionary store object that represents the application's .ini file.
	@see CEikApplication */
	virtual CDictionaryStore* OpenIniFileLC(RFs& aFs) const = 0;
public: // enquiry functions
	IMPORT_C virtual TFileName AppFullName() const; // returns the full path and name of the app
	/** Returns the capabilities of the application.

	Application capability information is represented by an instance of a TApaAppCapability
	object wrapped in a packaged modifiable buffer.

	The function is called from a number of places within the application framework.

	An implementation of this function is supplied by the UI framework.

	@param aInfo A packaged modifiable buffer descriptor (a TPckgBuf), encapsulating
	a TApaAppCapability object.
	@see CEikApplication
	@see TApaAppCapability
	@see TPckgBuf */
	virtual void Capability(TDes8& aInfo) const = 0;
public:	// accessor function
	IMPORT_C TFileName DllName() const;
	IMPORT_C ~CApaApplication();
	IMPORT_C virtual void NewAppServerL(CApaAppServer*& aAppServer);
protected:
	IMPORT_C CApaApplication();
public: // internal use only
	void SetAppFileNameRef(const RBuf& aFileName);
private:
	IMPORT_C virtual void CApaApplication_Reserved1();
	IMPORT_C virtual void CApaApplication_Reserved2();
private:
	const RBuf* iAppFileNameRef;  // not owned
	TUid iEComDtorKey;
//	friend class CApaProcess;
	friend class TApaApplicationFactory; // so that it can access iDtorKey
private:
	TInt iCApaApplication_Reserved1;
	};

/** The process hosting one or more documents (APPARC). */

class CApaProcess : public CBase
// Genuine apaproc.h definition, verbatim (same virtual order, same members).
	{
public:
	IMPORT_C static CApaProcess* NewL(const RFs& aFs);
	IMPORT_C void ResetL();
	// static utility functions
	IMPORT_C static CStreamDictionary* ReadRootStreamLC(RFs& aFs,CFileStore*& aStore, const TDesC& aDocFullFileName, TUint aFileMode); // opens aDocFileName as aStore and returns the stream dictionary contained in its root stream on the cleanup stack
	IMPORT_C static CStreamDictionary* ReadRootStreamLC(CFileStore*& aStore, const RFile& aFile);
	IMPORT_C static void WriteRootStreamL(CPersistentStore& aStore, CStreamDictionary& aStreamDic, const CApaApplication& aApp);
	IMPORT_C static void WriteRootStreamL(CPersistentStore& aStore, CStreamDictionary& aStreamDic, const TApaAppIdentifier& aAppId);
	IMPORT_C static TApaAppIdentifier ReadAppIdentifierL(const CStreamStore& aStore, const CStreamDictionary& aStreamDic);
	IMPORT_C static void WriteAppIdentifierL(CStreamStore& aStore, CStreamDictionary& aStreamDic, const TApaAppIdentifier& aAppId);
	// document management
	// One overload, by value, exactly as apparchitecture/inc/apaproc.h
	// declares it: that is the only form APPARC exports (APPARCU.DEF @166), and
	// its mangling is the ABI. A TUid or a factory reference converts implicitly
	// (TApaApplicationFactory's own constructors are APPARC exports), so an
	// invented `AddNewDocumentL(TUid)`/`(const TApaApplicationFactory&)` overload
	// has no resident body anywhere and can only ever be a zero-return stub.
	IMPORT_C CApaDocument* AddNewDocumentL(TApaApplicationFactory aApplicationFactory);
	IMPORT_C CApaDocument* OpenNewDocumentL(CFileStore*& aStore, CStreamDictionary*& aStreamDic, const TDesC& aDocFullFileName, TUint aFileMode); // Open a file and restore the contained document
	IMPORT_C void DestroyDocument(CApaDocument* aDoc); // Removes a doc (identified by the object) from the list and destroys it. Also removes the app and closes the AppDll if appropriate.
	// setter functions
	IMPORT_C void SetMainDocument(CApaDocument* aDocument);
	IMPORT_C void SetMainDocFileName(const TDesC& aMainDocFileName); // panics if the descriptor is too long
	IMPORT_C void SetMainDocFileNameL(const TDesC& aMainDocFileName);
	// accessor functions
	IMPORT_C TPtrC MainDocFileName() const;
	inline RFs& FsSession() const;
	inline CApaDocument* MainDocument() const;

	IMPORT_C ~CApaProcess();
protected:
	IMPORT_C CApaProcess();
	IMPORT_C CApaProcess(const RFs& aFs);
	IMPORT_C void ConstructL();
	IMPORT_C void ConstructL(TProcessId aParentProcessId);

	IMPORT_C virtual void CApaProcess_Reserved1();
	IMPORT_C virtual void CApaProcess_Reserved2();
private:
	RApaApplication* AddAppL(TApaApplicationFactory aApplicationFactory);
	void RemoveApp(RApaApplication* aApp);
	CApaDocument* CreateDocL(CApaApplication* aApp);
	RApaApplication* FindAppInListL(const TDesC& aAppFileName,TUid aUid) const; // returns NULL if not in list
	static void DoReadRootStreamL(CStreamDictionary& aStreamDictionary, const CFileStore& aStore);
	void DeleteAllDocs();
	void MarkApplicationForAsyncRemoval(const CApaApplication* aApp);
	static TInt IdleRemoveApplications(TAny* aApaProcess);
	void RemoveMarkedApplications();
private:
	CArrayPtrFlat<RApaApplication>* iAppList; // array of apps in use
	CArrayPtrFlat<CApaDocument>* iDocList; // array of documents (1 main + n embedded)
	CApaDocument* iMainDoc;
	HBufC* iMainDocFileName;
	RFs iFsSession; // file server session for doc store
	CIdle* iAsyncAppRemover;
	CApaParentProcessMonitor* iMonitor;
	TInt iCApaProcess_Reserved1;
	};

// inlines //
inline RFs& CApaProcess::FsSession()const
	{ return (RFs&)iFsSession; } //lint !e1536 Exposing low access member - Kept for backward BC

inline CApaDocument* CApaProcess::MainDocument()const
	{ return iMainDoc; }

#endif // __APPARC_H_STUB__
