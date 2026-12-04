// icl/imagedata.h -- SUBSTITUTE for the SDK ICL image-data header.
//
// Belongs to qemu-port/genuine/providers/wsgd/ (WSGRAPHICDRAWER.DLL provider).
// windowserver/inc/W32STDGRAPHIC.H:22 includes <icl/imagedata.h> unconditionally
// and uses one type from it:
//
//   CWsGraphicBitmapAnimation::CFrame   TFrameInfo iFrameInfo;   (by value)
//   ...                                 TFrameInfo FrameInfo() const;
//                                       void SetFrameInfo(const TFrameInfo&);
//
// nonnga/graphicdrawer/graphicmsgbuf.cpp includes W32STDGRAPHIC.H, so the type
// must be complete.  ICL itself is not in this tree, so TFrameInfo is the port's
// own declaration of the documented ICL frame descriptor: member ORDER follows
// the SDK's (iFlags, pixel geometry, twip geometry, delay, background colour)
// because CFrame stores one by value and another image compiling the same
// header must agree.  Nothing in the drawer unit reads a member -- CFrame and
// its accessors live in the closed client library, not in this DLL -- so no ICL
// behaviour is implied by this declaration.
#ifndef __WSGD_ICL_IMAGEDATA_H_STUB__
#define __WSGD_ICL_IMAGEDATA_H_STUB__

#include <e32std.h>

/** Description of one frame of an image (ICL). */
class TFrameInfo
	{
public:
	TFrameInfo() : iFlags(0), iDelay(0), iBackgroundColor(KRgbWhite.Value()) {}

	/** TFrameInfo::TFlags */
	TInt iFlags;
	TSize iOverallSizeInPixels;
	TSize iFrameSizeInPixels;
	TPoint iFrameCoordsInPixels;
	TSize iOverallSizeInTwips;
	TSize iFrameSizeInTwips;
	TPoint iFrameCoordsInTwips;
	TInt iDelay;
	TInt iBackgroundColor;
	};

#endif // __WSGD_ICL_IMAGEDATA_H_STUB__
