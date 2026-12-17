; Inno Setup 6 - installer per SDR Connect MM decoder (1.1.0 beta)
; Compilare DOPO PyInstaller: richiede dist\SDRConnectMMDecoder\

#define MyAppName "SDR Connect MM decoder"
#define MyAppVersion "1.1.0-beta"
#define MyAppExe "SDRConnectMMDecoder.exe"

[Setup]
AppId={{7D3E91A4-52B8-4C60-A1F7-9B04C8E2D5A6}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=SDR Connect MM decoder
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=SDRConnectMMDecoder-Setup-{#MyAppVersion}
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern
UninstallDisplayIcon={app}\icon_sdrc.ico
SetupIconFile=..\assets\icon_sdrc.ico

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\SDRConnectMMDecoder\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs
Source: "..\assets\icon_sdrc.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\MANUALE_SDRCONNECT.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme
Source: "..\docs\MANUALE.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; IconFilename: "{app}\icon_sdrc.ico"
Name: "{autoprograms}\{#MyAppName} - Manuale"; Filename: "{app}\MANUALE_SDRCONNECT.txt"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; IconFilename: "{app}\icon_sdrc.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{userappdata}\FlexCWSkimmer\config_sdrconnect.json"
