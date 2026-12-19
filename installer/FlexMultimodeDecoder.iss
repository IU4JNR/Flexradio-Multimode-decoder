; Inno Setup 6 - installer per Flex Multimode Decoder
; Compilare DOPO aver eseguito PyInstaller: richiede dist\FlexMultimodeDecoder\

#define MyAppName "Flex Multimode Decoder"
#define MyAppVersion "1.10 beta"
#define MyAppExe "FlexMultimodeDecoder.exe"

[Setup]
AppId={{7E3B5C2A-91D4-4F6E-8A17-C4B2D9E05F68}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=IU4JNR
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Flex MM Dec v. 1.10 beta
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern
UninstallDisplayIcon={app}\icon.ico
SetupIconFile=..\assets\icon.ico

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "firewall"; Description: "Consenti l'app nel firewall di Windows (necessario per ricevere lo stream DAX IQ dalla radio) / Allow the app through Windows Firewall (needed for the DAX IQ stream)"; GroupDescription: "Rete / Network:"

[Files]
Source: "..\dist\FlexMultimodeDecoder\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion createallsubdirs
Source: "..\assets\icon.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\Manuale_Flex_Multimode_Decoder.pdf"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\Manuale_Flex_Multimode_Decoder.html"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\Manual_Flex_Multimode_Decoder_EN.pdf"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\Manual_Flex_Multimode_Decoder_EN.html"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; IconFilename: "{app}\icon.ico"
Name: "{autoprograms}\{#MyAppName} - Manuale (PDF)"; Filename: "{app}\Manuale_Flex_Multimode_Decoder.pdf"; Languages: italian
Name: "{autoprograms}\{#MyAppName} - Manual (PDF, English)"; Filename: "{app}\Manual_Flex_Multimode_Decoder_EN.pdf"; Languages: italian
Name: "{autoprograms}\{#MyAppName} - Manual (PDF)"; Filename: "{app}\Manual_Flex_Multimode_Decoder_EN.pdf"; Languages: english
Name: "{autoprograms}\{#MyAppName} - Manuale (PDF, italiano)"; Filename: "{app}\Manuale_Flex_Multimode_Decoder.pdf"; Languages: english
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#MyAppName}"""; Flags: runhidden; Tasks: firewall
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""{#MyAppName}"" dir=in action=allow program=""{app}\{#MyAppExe}"" enable=yes profile=private,domain"; Flags: runhidden; Tasks: firewall; StatusMsg: "Configurazione del firewall..."
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""{#MyAppName}"""; Flags: runhidden; RunOnceId: "DelFirewallRule"

[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\FlexMultimodeDecoder"; Check: not UpdateInProgress

[Code]
{ /UPDATE: aggiornamento lanciato dal programma. La versione precedente viene disinstallata (in silenzio) prima di installare la nuova;
  le impostazioni dell'utente in %APPDATA% non vengono cancellate. }
function UpdateInProgress: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/UPDATE') = 0 then Result := True;
end;

function InitializeSetup: Boolean;
var
  U: String;
  RC: Integer;
begin
  Result := True;
  if RegQueryStringValue(HKLM, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7E3B5C2A-91D4-4F6E-8A17-C4B2D9E05F68}_is1',
                         'UninstallString', U) then
  begin
    U := RemoveQuotes(U);
    if FileExists(U) then
      Exec(U, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /UPDATE', '', SW_HIDE, ewWaitUntilTerminated, RC);
  end;
end;

{ La lingua scelta nell'installer diventa la lingua di menu, interfaccia e guida in linea (file lang.txt letto dal programma) }
procedure CurStepChanged(CurStep: TSetupStep);
var
  L: String;
begin
  if CurStep = ssPostInstall then
  begin
    if ActiveLanguage = 'english' then L := 'en' else L := 'it';
    SaveStringToFile(ExpandConstant('{app}\lang.txt'), L, False);
  end;
end;
