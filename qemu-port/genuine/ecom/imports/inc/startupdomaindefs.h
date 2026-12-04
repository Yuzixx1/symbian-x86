// startupdomaindefs.h -- SUBSTITUTE for the SDK System State domain header.
//
// CEComServer joins the startup-state domain hierarchy so the registrar learns
// when the device has finished booting (EComServer.cpp:152-156).  The hierarchy
// id and the domain state type are the genuine ones
// (kernelhwsrv/userlibandfileserver/domainmgr/inc/domaindefs.h); what that
// header does not carry are the two *domain* ids.
//
// Those two numbers are this port's stand-ins, and that is worth being exact
// about: KDmIdNone/KDmIdRoot/KDmIdApps/KDmIdUiApps are the only domain ids any
// file in this tree defines (domaindefs.h:293-326) and the SDK header that names
// the System State services domains is not part of kernelhwsrv/ or
// upstream-symbian/, so they take the next free ids.  Nothing on the image
// checks them today -- there is no domain server -- so they only have to be
// distinct and stable.  TStartupStateIdentifier lives in this chunk's
// substitute <startup.hrh>, which is where the Framework sources include it
// from.
#ifndef __STARTUPDOMAINDEFS_H_STUB__
#define __STARTUPDOMAINDEFS_H_STUB__

#include <domaindefs.h>

static const TDmDomainId KBaseServicesDomain3  = 0x04;
static const TDmDomainId KSM2OSServicesDomain3 = 0x05;

#endif
