; Instalador do cliente V2. Identidade própria: nunca atualiza a versão 1.x por cima.
; Compilar com scripts\build-installer.ps1 (define AppEnv e AppVersion).
#ifndef AppEnv
  #define AppEnv "homologacao"
#endif
#ifndef AppVersion
  #error Informe /DAppVersion
#endif

#if AppEnv == "homologacao"
  #define AppGuid "E2CEFB6A-1370-425A-AEF2-2C81FADB35ED"
  #define AppLabel "Gaúcha - Controle de Atestados 2 (HOMOLOGAÇÃO)"
  #define DirName "GauchaControle2-Homologacao"
#elif AppEnv == "producao"
  #define AppGuid "E738EF2D-8839-42EA-BBBE-3DD889D81E2A"
  #define AppLabel "Gaúcha - Controle de Atestados 2"
  #define DirName "GauchaControle2"
#else
  #error AppEnv deve ser homologacao ou producao
#endif

#define AppExe "GauchaControle.exe"
#define V1Key "Software\Microsoft\Windows\CurrentVersion\Uninstall\{4F08A76E-6775-4A5B-9EE4-25EA34AB1E52}_is1"

[Setup]
AppId={{{#AppGuid}}
AppName={#AppLabel}
AppVersion={#AppVersion}
AppVerName={#AppLabel} {#AppVersion} (experimental)
AppPublisher=Gaúcha Alimentação Coletiva
DefaultDirName={localappdata}\Programs\{#DirName}
DefaultGroupName={#AppLabel}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist\installer
OutputBaseFilename=GauchaControle2-Setup-{#AppVersion}-{#AppEnv}-experimental-x64
SetupIconFile=..\app\assets\GauchaControle.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#AppExe}
AppMutex=GauchaControleV2-{#AppEnv}
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=2.0.0.1
VersionInfoCompany=Gaúcha Alimentação Coletiva
VersionInfoDescription={#AppLabel}
VersionInfoProductName=Gaúcha - Controle de Atestados 2
SetupLogging=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos adicionais:"; Flags: checkedonce

[Files]
; Inclui config\cliente.json e config\ca.pem (somente o certificado público).
; Um ajuste técnico feito em %LOCALAPPDATA%\GauchaControle\V2\<ambiente> tem precedência
; e não é tocado por atualizações.
Source: "..\dist\GauchaControle\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppLabel}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppLabel}"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir {#AppLabel}"; Flags: nowait postinstall skipifsilent unchecked

[Code]
var
  RemovedV1: Boolean;

function V1Command(var Command: String): Boolean;
begin
  Result := RegQueryStringValue(HKCU, '{#V1Key}', 'UninstallString', Command)
    or RegQueryStringValue(HKLM64, '{#V1Key}', 'UninstallString', Command)
    or RegQueryStringValue(HKLM32, '{#V1Key}', 'UninstallString', Command);
end;

{ A versão 1 só é desinstalada a pedido. No modo silencioso nada é removido. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Command, Question: String;
  Code: Integer;
begin
  Result := '';
  if not V1Command(Command) then
    exit;
  Log('Versão 1.x detectada.');
  if WizardSilent then
    exit;
  Question := 'A versão 1.x do Controle de Atestados está instalada neste computador.' + #13#10
    + 'Seus dados, documentos e backups são preservados pela desinstalação.' + #13#10#13#10;
  if '{#AppEnv}' <> 'producao' then
    Question := Question + 'ATENÇÃO: esta é a versão de HOMOLOGAÇÃO. A versão 1.x continua '
      + 'sendo a operacional; remova-a somente em um computador de teste.' + #13#10#13#10;
  Question := Question + 'Desinstalar a versão 1.x agora?';
  if MsgBox(Question, mbConfirmation, MB_YESNO or MB_DEFBUTTON2) <> IDYES then
    exit;
  if not Exec(RemoveQuotes(Command), '', '', SW_SHOW, ewWaitUntilTerminated, Code) then
    Result := 'Não foi possível iniciar a desinstalação da versão 1.x.'
  else
    RemovedV1 := not V1Command(Command);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Code: Integer;
begin
  if (CurStep = ssPostInstall) and RemovedV1 and not WizardSilent then
    if MsgBox('Os dados locais da versão 1.x foram preservados. Deseja ver a opção de '
      + 'apagá-los? (O recomendado é manter.)', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      Exec(ExpandConstant('{app}\{#AppExe}'), '--limpar-dados-v1', '', SW_SHOW,
        ewWaitUntilTerminated, Code);
end;

{ Ajustes técnicos, logs e cópias temporárias deste usuário: preservados por padrão. }
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Code: Integer;
begin
  if (CurUninstallStep = usUninstall) and not UninstallSilent then
    if DirExists(ExpandConstant('{localappdata}\GauchaControle\V2\{#AppEnv}')) then
      if MsgBox('Deseja apagar também as configurações e logs locais deste usuário? '
        + '(Não afeta o servidor, os dados dos atestados nem outros usuários.)',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        Exec(ExpandConstant('{app}\{#AppExe}'), '--limpar-dados-v2', '', SW_SHOW,
          ewWaitUntilTerminated, Code);
end;
