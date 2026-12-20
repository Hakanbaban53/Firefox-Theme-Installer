; Inno Setup script for the Windows installer. Built by tools/build.py:
;   iscc /DAppVersion=3.0.0 /DSourceDir=dist\onedir\Firefox-Theme-Installer
;        /DOutputDir=dist\release /DOutputName=Firefox-Theme-Installer-3.0.0-Windows-Setup
;        packaging\windows\installer.iss

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\onedir\Firefox-Theme-Installer"
#endif
#ifndef OutputDir
  #define OutputDir "..\..\dist\release"
#endif
#ifndef OutputName
  #define OutputName "Firefox-Theme-Installer-Setup"
#endif

#define AppName "Firefox Theme Installer"
#define AppExe "Firefox-Theme-Installer.exe"

[Setup]
AppId={{6B0E8D47-3C2A-4F61-9E58-7F4B1D2C9A10}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Hakan İSMAİL
AppPublisherURL=https://github.com/Hakanbaban53/Firefox-Theme-Installer
AppSupportURL=https://github.com/Hakanbaban53/Firefox-Theme-Installer/issues
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; installs for the current user without admin rights, or for everyone if they choose
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}
SetupIconFile=..\..\src\firefox_theme_installer\assets\app-icon.ico
UninstallDisplayIcon={app}\{#AppExe}
LicenseFile=..\..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

; Settings and downloads in %LOCALAPPDATA%\Firefox Theme Installer are kept on
; uninstall, so a reinstall keeps the language and the theme list.
