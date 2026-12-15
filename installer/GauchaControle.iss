#define MyAppName "Gaúcha - Controle de Atestados"
#define MyAppVersion "1.1.0"
#define MyAppExeName "GauchaControle.exe"

[Setup]
AppId={{4F08A76E-6775-4A5B-9EE4-25EA34AB1E52}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Gaúcha Alimentação Coletiva
DefaultDirName={localappdata}\Programs\GauchaControle
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist\installer
OutputBaseFilename=GauchaControle-Setup-1.1.0-x64
SetupIconFile=..\app\assets\GauchaControle.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExeName}
CloseApplications=yes
RestartApplications=no
VersionInfoVersion=1.1.0.0
VersionInfoDescription=Gaúcha Controle de Atestados
VersionInfoProductName={#MyAppName}
SetupLogging=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos adicionais:"; Flags: checkedonce

[Files]
Source: "..\dist\GauchaControle\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir Gaúcha - Controle de Atestados"; Flags: nowait postinstall skipifsilent unchecked

; Os dados permanecem em LocalAppData\SSTControl\Producao.
; Nenhuma regra de desinstalação remove dados, contas ou backups.
