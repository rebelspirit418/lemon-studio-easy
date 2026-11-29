; Inno Setup script: an ordinary Windows installer for Lemon Studio Easy.
; It installs into Program Files, adds Start menu and desktop shortcuts and registers an uninstaller
; (Control Panel > Programs and Features).

#define AppName "Lemon Studio Easy"
#define AppVersion "0.0.3-easy"

[Setup]
AppId={{6C2F4B1E-9A7D-4E3B-8F21-5D0C3A9B7E44}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Lemon Studio (community build)
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\lemonstudio.exe
OutputDir=Output
OutputBaseFilename=LemonStudioEasy-Setup
SetupIconFile=..\crates\os-app\assets\lemonstudio.ico
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\target\release\lemonstudio.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\ЧТО ИЗМЕНЕНО.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\lemonstudio.exe"
Name: "{group}\Удалить {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\lemonstudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\lemonstudio.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
