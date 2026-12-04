// bautils.h -- PORT GLUE, not upstream source.
//
// File utilities (BAFL).  Superset of the graphics chunk's substitute: CONE
// also copies and abbreviates file names and creates directories.  Bodies are
// link stubs, so nothing is copied and no directory is created.
#ifndef __BAUTILS_H_STUB__
#define __BAUTILS_H_STUB__

#include <e32std.h>
#include <e32base.h>
#include <f32file.h>
#include <badesca.h>

/** Sort table for CDir listings (BAFL). */
class CBaflFileSortTable : public CBase
	{
public:
	~CBaflFileSortTable();
	IMPORT_C void ConstructFromResourceL(TResourceReader& aReader);
	IMPORT_C void ConstructFromResourceL(RResourceReader& aReader);
	IMPORT_C TInt Find(const TDesC& aString) const;
	IMPORT_C TInt Find(const TUid& aKeyUid, TKeyArrayFix& aKey, TInt& aPos) const;
	IMPORT_C TUid operator[](TInt aIndex) const;

private:
	TInt iReserved[8];
	};

/** File lock-release modes (BAFL/F32 extension used by EikFileUtils). */
enum TFileLockFlag
	{
	EReleaseLockNoAccess = 0x00,
	EReleaseLockReadOnly = 0x01,
	};

typedef TUint TFileLockFlags;

class BaflUtils
	{
public:
	// Genuine BAFL ordinals 276/453 take const RFs&; non-const mangling made
	// these zero-return stubs in CONE/EIKCORE, skipping the resource load.
	IMPORT_C static TInt NearestLanguageFile(const RFs& aFs, TFileName& aFileName);
	IMPORT_C static TInt NearestLanguageFile(const RFs& aFs, TFileName& aFileName,
	                                         TLanguage& aLanguage);
	// Genuine BAFL exports FileExists(const RFs&, const TDesC&) -- BAFLu.DEF
	// ordinal 257.  A non-const RFs& mangled differently and silently became
	// a zero-return absent-library stub, so PreDocConstructL never saw the
	// app resource file and CCoeEnv's resource-file array stayed empty.
	IMPORT_C static TBool FileExists(const RFs& aFs, const TDesC& aFileName);
	IMPORT_C static TBool FolderExists(RFs& aFs, const TDesC& aFolderName);
	IMPORT_C static TInt CopyWithTruncation(RFs& aFs, const TDesC& aSource,
	                                        const TDesC& aTarget);
	IMPORT_C static TInt CopyWithTruncation(TDes& aTarget, const TDesC& aSource);
	IMPORT_C static TInt EnsurePathExistsL(RFs& aFs, const TDesC& aFileName);
	IMPORT_C static void AbbreviateFileName(const TDesC& aFullName,
	                                        TDes& aAbbreviatedName);
	IMPORT_C static TInt Parse(const TDesC& aFullName, TDes& aDrive,
	                           TDes& aPath, TDes& aName, TDes& aExt);
	IMPORT_C static TInt PathExists(RFs& aFs, const TDesC& aPath);
	IMPORT_C static TInt IsFolder(RFs& aFs, const TDesC& aFullName,
	                              TBool& aIsFolder);
	IMPORT_C static TFileName FolderNameFromFullName(const TDesC& aFullName);
	IMPORT_C static TFileName DriveAndPathFromFullName(const TDesC& aFullName);
	IMPORT_C static TFileName RootFolderPath(const TBuf<1> aDriveLetter);
	IMPORT_C static TInt CheckFolder(RFs& aFs, const TDesC& aFolderName);
	IMPORT_C static TInt CheckWhetherFullNameRefersToFolder(const TDesC& aFullName,
	                                                        TBool& aIsFolder);
	IMPORT_C static TInt MostSignificantPartOfFullName(const TDesC& aFullName,
	                                                   TDes& aMostSignificantPart);
	IMPORT_C static TInt CopyFile(RFs& aFs, const TDesC& aSource,
	                              const TDesC& aTarget, TUint aSwitch);
	IMPORT_C static TInt RenameFile(RFs& aFs, const TDesC& aOldName,
	                                const TDesC& aNewName, TUint aSwitch);
	IMPORT_C static TInt DeleteFile(RFs& aFs, const TDesC& aFullName,
	                                TUint aSwitch);
	IMPORT_C static TInt DiskIsReadOnly(RFs& aFs, const TDesC& aFullName,
	                                    TBool& aIsReadOnly);
	IMPORT_C static TInt RemoveSystemDirectory(CDir& aDir);
	IMPORT_C static void UpdateDiskListL(const RFs& aFs, CDesC16Array& aArray,
	                                     TBool aIncludeRom, TDriveNumber aDriveNumber);
	IMPORT_C static TBool IsFirstDriveForSocket(TDriveUnit aDriveUnit);
	IMPORT_C static TInt UidTypeMatches(const TUidType& aFileUid,
	                                    const TUidType& aMatchUid);
	IMPORT_C static TInt SortByTable(CDir& aDir, CBaflFileSortTable* aTable);
	IMPORT_C static TInt Parse(const TDesC& aName);
	IMPORT_C static TInt ValidateFolderNameTypedByUserL(const TDesC& aFolderName,
	                                                     TFileName& aValidFolderName);
	IMPORT_C static TInt ValidateFolderNameTypedByUserL(RFs& aFs,
	                                                     const TDesC& aFolderName,
	                                                     const TDesC& aInitialPath,
	                                                     TFileName& aValidFolderName);
	IMPORT_C static void ReleaseIdealLanguage();
	IMPORT_C static TInt GetDowngradePathL(RFs& aFs, TLanguage aLanguage,
	                                       RArray<TLanguage>& aDowngradePath);
	IMPORT_C static TInt SetIdealLanguage(TLanguage aLanguage);
	};

#endif // __BAUTILS_H_STUB__
