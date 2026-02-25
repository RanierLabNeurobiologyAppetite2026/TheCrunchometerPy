; Inno Setup Script for The Crunchometer — Windows Installer
;
; This script creates a professional setup wizard that installs
; The Crunchometer on Windows. It is compiled by Inno Setup (iscc)
; inside the GitHub Actions workflow after PyInstaller builds the .exe.
;
; Features:
;   - License agreement screen (MIT License)
;   - Install location picker (default: C:\Program Files\TheCrunchometer)
;   - Start Menu shortcuts (app + uninstall)
;   - Optional Desktop shortcut
;   - Entry in "Add/Remove Programs" for clean uninstall
;   - Custom icon for installer and app shortcuts
;
; Usage (from crunchometer_python/ directory):
;   iscc installer_windows.iss

#define MyAppName "The Crunchometer"
#define MyAppVersion "2.0.0"
#define MyAppPublisher "Laboratory Neurobiology of Appetite, CINVESTAV"
#define MyAppURL "https://github.com/RanierLabNeurobiologyAppetite2026/TheCrunchometerPy"
#define MyAppExeName "TheCrunchometer.exe"

[Setup]
; Unique application identifier (generated GUID — do not change between versions)
AppId={{B7E3F2A1-8C4D-4F5E-9A6B-1D2E3F4A5B6C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/issues
AppUpdatesURL={#MyAppURL}/releases
DefaultDirName={autopf}\TheCrunchometer
DefaultGroupName={#MyAppName}
; Show license during installation
LicenseFile=..\LICENSE.txt
; Output installer file name and location
OutputDir=dist
OutputBaseFilename=Setup_TheCrunchometer-{#MyAppVersion}-Windows-x64
; Use the app icon for the installer itself
SetupIconFile=TheCrunchometer.ico
; Require 64-bit Windows
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Compression settings (solid LZMA2 for best compression)
Compression=lzma2
SolidCompression=yes
; Modern wizard style
WizardStyle=modern
; Uninstall icon
UninstallDisplayIcon={app}\{#MyAppExeName}
; Minimum Windows version: Windows 10
MinVersion=10.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
; Optional Desktop shortcut (checked by default)
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
; Install all files from the PyInstaller dist folder
Source: "dist\TheCrunchometer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Include the license file in the install directory
Source: "..\LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Start Menu shortcut
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\{#MyAppExeName}"
; Start Menu uninstall shortcut
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
; Desktop shortcut (if user selected the task)
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; IconFilename: "{app}\{#MyAppExeName}"

[Run]
; Option to launch the app after installation
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
