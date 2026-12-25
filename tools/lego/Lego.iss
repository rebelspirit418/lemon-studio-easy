#define AppName "Лего из песни"
[Setup]
AppId={{0F6D1E52-3C1B-4B57-9C55-7A2E4C6B1D90}
AppName={#AppName}
AppVersion=2.0
DefaultDirName={localappdata}\Programs\Lego iz pesni
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=Lego-Setup
SetupIconFile=..\..\crates\os-app\assets\lemonstudio.ico
UninstallDisplayIcon={app}\Lego.exe
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
[Files]
Source: "..\..\dist\Lego\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs
Source: "NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Lego.exe"
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Lego.exe"
[Run]
Filename: "{app}\Lego.exe"; Description: "Запустить"; Flags: nowait postinstall skipifsilent
