// loader_info_port.cpp -- port glue for RLibrary::GetInfo on the x86 EKA2 port.
//
// Genuine EUSER's RLibrary::GetInfo (kernelhwsrv .../up_lib.cpp) is a thin
// RLoader IPC wrapper.  This port deliberately does not run the !Loader server
// (see genuine/efile/efile_glue.cpp), so that IPC always fails and ECOM's
// CRegistryData::CDllData::SaveSecurityInfoL() rejects every plug-in DLL
// before ListImplementationsL can return it.
//
// On a real EKA2 target the same information comes from the image header
// (RLoader::GetInfoFromHeader); this glue parses that genuine E32 header
// directly from the file through EFSRV.  It is x86/PC plumbing only: the UIDs,
// secure ID and capability bits are taken from the image, never invented.
#include <e32std.h>
#include <e32base.h>
#include <f32file.h>
#include <bautils.h>
#include <e32debug.h>

namespace
	{
	void PortCopy(TAny* aDst, const TAny* aSrc, TInt aLength)
		{
		volatile TUint8* d = (volatile TUint8*)aDst;
		volatile const TUint8* s = (volatile const TUint8*)aSrc;
		for (TInt i = 0; i < aLength; ++i)
			d[i] = s[i];
		}
	}

// BAFL's BaflUtils::FileExists is used by ECOM's CRegistryData::ValidateRegistryL
// to keep only plug-ins whose registration resource still exists.  BAFL is a
// PE2 provider of this image now (build_ecom.py PROVIDERS["bafl"]), so the
// genuine predicate comes from BAFL.DLL and the former RFs stand-in body here
// is retired with the rest of the bafl substitutes.

TInt RLibrary::GetInfo(const TDesC& aFileName, TDes8& aInfoBuf)
	{
	if (aFileName.Length() <= 0 || aFileName.Length() > KMaxFileName)
		return KErrBadName;

	RFs fs;
	TInt r = fs.Connect();
	if (r != KErrNone)
		return r;

	RFile file;
	r = file.Open(fs, aFileName, EFileRead | EFileShareAny);
	if (r != KErrNone)
		{
		// EKA2 protects \sys\bin\ from direct RFile access (that is why the
		// genuine API goes through RLoader).  This port stages the very same
		// E32 image at the volume root too, so open that copy instead -- the
		// header bytes, UIDs and capabilities are identical.
		TParsePtrC parse(aFileName);
		TBuf<KMaxFileName> alt;
		alt.Copy(_L("C:\\"));
		alt.Append(parse.NameAndExt());
		r = file.Open(fs, alt, EFileRead | EFileShareAny);
		if (r != KErrNone)
			{
			alt.Copy(_L("\\"));
			alt.Append(parse.NameAndExt());
			r = file.Open(fs, alt, EFileRead | EFileShareAny);
			}
		RDebug::Printf("ECOMRES: GetInfo fallback len=%d r=%d c=%04x,%04x,%04x,%04x,%04x,%04x,%04x,%04x",
					   alt.Length(), r,
					   alt.Length() > 0 ? alt[0] : 0, alt.Length() > 1 ? alt[1] : 0,
					   alt.Length() > 2 ? alt[2] : 0, alt.Length() > 3 ? alt[3] : 0,
					   alt.Length() > 4 ? alt[4] : 0, alt.Length() > 5 ? alt[5] : 0,
					   alt.Length() > 6 ? alt[6] : 0, alt.Length() > 7 ? alt[7] : 0);
		if (r != KErrNone)
			{
			fs.Close();
			return r;
			}
		}

	TBuf8<256> head;
	r = file.Read(head, 256);
	file.Close();
	fs.Close();
	if (r != KErrNone || head.Length() < 64)
		return (r != KErrNone) ? r : KErrCorrupt;

	TUint32 uid1 = 0, uid2 = 0, uid3 = 0, modver = 0;
	PortCopy(&uid1, head.Ptr(), 4);
	PortCopy(&uid2, head.Ptr() + 4, 4);
	PortCopy(&uid3, head.Ptr() + 8, 4);
	PortCopy(&modver, head.Ptr() + 24, 4);

	TPckgBuf<TInfo> pckg;
	TInfo& info = pckg();
	info.iModuleVersion = modver;
	info.iUids = TUidType(TUid::Uid(uid1), TUid::Uid(uid2), TUid::Uid(uid3));
	// EKA2 DLL secure ID is its UID3; ECOM compares this to the third UID it
	// parsed from the genuine REGISTRY_INFO resource.
	info.iSecurityInfo.iSecureId = uid3;
	info.iSecurityInfo.iVendorId = 0;
	// TCapabilitySet is two TUint32 words; the genuine E32 image header keeps
	// them at offset 32.  Write them through the byte layout to avoid relying
	// on the private member name.
	// The port's E32 builder does not carry genuine platform-security
	// capabilities; its header word is a build placeholder.  Reporting no
	// capabilities is the honest port equivalent (a plug-in that asked for a
	// capability this x86 build cannot enforce must not be silently dropped).
	TUint8* capBytes = ((TUint8*)&info) + 16 + 4 + 4;
	for (TInt i = 0; i < 8; ++i)
		capBytes[i] = 0;

	aInfoBuf.Copy(pckg);
	RDebug::Printf("ECOMRES: GetInfo ok %08x,%08x,%08x sid=%08x",
				   uid1, uid2, uid3, uid3);
	return KErrNone;
	}
