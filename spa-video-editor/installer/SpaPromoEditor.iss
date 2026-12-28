; Windows installer for Spa Promo Editor.
; build_windows.bat runs this file for you and makes installer\Output\SpaPromoEditor-Setup.exe.
; To run it by hand: open it in Inno Setup and click Build > Compile.
; Inno Setup: https://jrsoftware.org/isdl.php

#define AppName "Spa Promo Editor"
#define AppVersion "1.4"
#define AppExe "SpaPromoEditor.exe"

[Setup]
AppId={{7C1B7E53-4B6A-4C2E-9E4B-8F1D0A2C5E11}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Sam's booking website
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputBaseFilename=SpaPromoEditor-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#AppName}
; SetupIconFile=app.ico

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Make a desktop shortcut"; GroupDescription: "Extras:"

[Files]
Source: "..\dist\SpaPromoEditor\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
; The licences folder and ffmpeg binaries are inside the built folder.

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Open {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\SpaPromoEditor"
