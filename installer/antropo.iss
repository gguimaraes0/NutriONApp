; Inno Setup: cria NutriON-Setup.exe (instalador comum do Windows, sem precisar de administrador).
#define AppName "NutriON"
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
OutputBaseFilename=NutriON-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=nutrion.ico
UninstallDisplayIcon={app}\NutriON.exe
UninstallDisplayName={#AppName}
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar um atalho na Área de Trabalho"; Flags: checkedonce

[Files]
Source: "..\dist\NutriON\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\NutriON.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\NutriON.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\NutriON.exe"; Description: "Abrir o NutriON agora"; Flags: nowait postinstall skipifsilent

; Os dados do paciente ficam em %APPDATA%\NutriON e NÃO são apagados ao desinstalar ou atualizar.
