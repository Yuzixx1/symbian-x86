/*
* Copyright (c) 2006-2009 Nokia Corporation and/or its subsidiary(-ies).
* All rights reserved.
* This component and the accompanying materials are made available
* under the terms of the "Eclipse Public License v1.0"
* which accompanies this distribution, and is available
* at the URL "http://www.eclipse.org/legal/epl-v10.html".
*
* Initial Contributors:
* Nokia Corporation - initial contribution.
*
* Description:         AppUi
*
* Derived from upstream-symbian/.../S60_SDK5.0/bctestpane/inc/bctestpaneappui.h
* (read-only upstream source), reduced to the status-pane/softkey chrome the
* BC test pane exercised and stripped of the bctestutil test driver.
*/

#ifndef C_BCTESTPANEAPPUI_H
#define C_BCTESTPANEAPPUI_H

#include <aknviewappui.h>

/**
 * CBCTestPaneAppUi application UI class.
 * Constructs the genuine AvKon status pane (R_AVKON_STATUS_PANE_LAYOUT_USUAL)
 * and the genuine softkey command set (R_AVKON_SOFTKEYS_OPTIONS_BACK), then
 * activates the single test view.
 */
class CBCTestPaneAppUi : public CAknViewAppUi
    {
public: // Constructors and destructor

    /**
     * Symbian 2nd phase constructor.
     */
    void ConstructL();

    /**
     * Destructor.
     */
    virtual ~CBCTestPaneAppUi();

public: // New functions

    /**
     * Switches the status pane to the usual layout, sets the title pane text
     * and installs the softkey command set.  Fails closed (leaves) when the
     * status pane or the CBA is not there.
     */
    void ConfigureStatusPaneL();

public: // From CAknAppUi / MEikCommandObserver

    /**
     * Handles user commands.
     * @param aCommand Command to be handled.
     */
    void HandleCommandL( TInt aCommand );
    };

#endif // C_BCTESTPANEAPPUI_H
