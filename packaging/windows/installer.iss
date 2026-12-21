; Inno Setup script for the Windows installer. Built by tools/build.py:
;   iscc /DAppVersion=3.0.1 /DArch=x64compatible /DAppExePath=dist\nuitka-onefile\Firefox-Theme-Installer.exe
;        /DOutputDir=dist\release /DOutputName=Firefox-Theme-Installer-3.0.1-Windows-Setup
;        packaging\windows\installer.iss
; The app is one .exe (Nuitka onefile), so that is all it installs.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef AppExePath
  #define AppExePath "..\..\dist\nuitka-onefile\Firefox-Theme-Installer.exe"
#endif
#ifndef Arch
  ; x64compatible (also installs on Windows on ARM, emulated) or arm64
  #define Arch "x64compatible"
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
ArchitecturesAllowed={#Arch}
ArchitecturesInstallIn64BitMode={#Arch}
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
Source: "{#AppExePath}"; DestDir: "{app}"; DestName: "{#AppExe}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; the copy the .exe unpacks itself to on first start (one folder per version)
Type: filesandordirs; Name: "{localappdata}\Firefox Theme Installer\app-*"

; Settings and downloads in %LOCALAPPDATA%\Firefox Theme Installer are kept on
; uninstall, so a reinstall keeps the language and the theme list.
