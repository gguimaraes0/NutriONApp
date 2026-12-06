; Inno Setup: cria NutriHR-Setup.exe (instalador comum do Windows, sem precisar de administrador).
#define AppName "NutriHR"
#define AppVersion "1.0.0"

[Setup]
AppId={{6E0E2A7B-4B5A-4C0D-9C57-3A1F5B7D2A10}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist-installer
OutputBaseFilename=NutriHR-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=nutrihr.ico
UninstallDisplayIcon={app}\NutriHR.exe
UninstallDisplayName={#AppName}
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na Área de Trabalho"; Flags: checkedonce

[Files]
Source: "..\dist\NutriHR\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\NutriHR.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\NutriHR.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\NutriHR.exe"; Description: "Abrir o NutriHR agora"; Flags: nowait postinstall skipifsilent

; Os dados do paciente ficam em %APPDATA%\NutriHR e NÃO são apagados ao desinstalar ou atualizar.
