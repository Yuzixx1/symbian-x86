/* xml/parser.h + xml/contenthandler.h -- substitutes for the XML framework
   (xmlframework) client headers.  The genuine XML framework component is not
   present in this workspace; these substitutes declare only the API surface
   the genuine tfxconfigparser.cpp / tfxconfigparser.h use, with signatures
   identical to the reference xmlframework public API.  All bodies are port
   stubs (zero-returning), never skin-server logic. */
#ifndef __XML_PARSER_H__
#define __XML_PARSER_H__

#include <e32base.h>

namespace Xml
    {

    NONSHARABLE_CLASS(RString)
        {
        public:
            RString() : iHandle(0) {}
            IMPORT_C const TDesC8& DesC() const;
        private:
            TUint32 iHandle;
        };

    NONSHARABLE_CLASS(RDocumentParameters)
        {
        public:
            RDocumentParameters() : iHandle(0) {}
        private:
            TUint32 iHandle;
        };

    NONSHARABLE_CLASS(RTagInfo)
        {
        public:
            RTagInfo() : iHandle(0) {}
            IMPORT_C RString LocalName() const;
            IMPORT_C RString Uri() const;
        private:
            TUint32 iHandle;
        };

    NONSHARABLE_CLASS(RAttribute)
        {
        public:
            IMPORT_C RTagInfo Attribute() const;
            IMPORT_C RString Value() const;
        private:
            TUint32 iHandle;
        };

    NONSHARABLE_CLASS(RAttributeArray)
        {
        public:
            RAttributeArray() : iHandle(0) {}
            IMPORT_C TInt Count() const;
            IMPORT_C RAttribute operator[]( TInt aIndex ) const;
        private:
            TUint32 iHandle;
        };

    NONSHARABLE_CLASS(MContentHandler)
        {
        public:
            virtual void OnStartDocumentL( const RDocumentParameters& aDocParam,
                TInt aErrorCode ) = 0;
            virtual void OnEndDocumentL( TInt aErrorCode ) = 0;
            virtual void OnStartElementL( const RTagInfo& aElement,
                const RAttributeArray& aAttributes, TInt aErrorCode ) = 0;
            virtual void OnEndElementL( const RTagInfo& aElement,
                TInt aErrorCode ) = 0;
            virtual void OnContentL( const TDesC8& aBytes, TInt aErrorCode ) = 0;
            virtual void OnStartPrefixMappingL( const RString& aPrefix,
                const RString& aUri, TInt aErrorCode ) = 0;
            virtual void OnEndPrefixMappingL( const RString& aPrefix,
                TInt aErrorCode ) = 0;
            virtual void OnIgnorableWhiteSpaceL( const TDesC8& aBytes,
                TInt aErrorCode ) = 0;
            virtual void OnSkippedEntityL( const RString& aName,
                TInt aErrorCode ) = 0;
            virtual void OnProcessingInstructionL( const TDesC8& aTarget,
                const TDesC8& aData, TInt aErrorCode ) = 0;
            virtual void OnError( TInt aErrorCode ) = 0;
            virtual TAny* GetExtendedInterface( const TInt32 aUid ) = 0;
            virtual ~MContentHandler() {}
        };

    NONSHARABLE_CLASS(CParser) : public CBase
        {
        public:
            IMPORT_C static CParser* NewL( const TDesC8& aMimeType,
                MContentHandler& aObserver );
            IMPORT_C ~CParser();
            IMPORT_C void ParseBeginL();
            IMPORT_C void ParseL( const TDesC8& aData );
            IMPORT_C void ParseL( const TDesC8& aData, TInt aErrorCode );
            IMPORT_C void ParseEndL();
        };

    } // namespace Xml

#endif // __XML_PARSER_H__
