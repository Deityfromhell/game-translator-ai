; Inno Setup installer script — build with:  iscc packaging\installer.iss
#define AppTitle "Game Translator AI"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define ExeName "GameTranslatorAI.exe"

[Setup]
; Same AppId as the 1.0.0 build, so this installer upgrades an existing install
AppId={{6F3C2E9A-8B41-4D7E-9C55-2A1B7E0F4D13}
AppName={#AppTitle}
AppVersion={#AppVersion}
AppPublisher={#AppTitle}
DefaultDirName={autopf}\Game Translator AI
DefaultGroupName={#AppTitle}
DisableProgramGroupPage=yes
OutputDir=..\dist\installer
OutputBaseFilename=GameTranslatorAI-Setup-{#AppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#ExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Files of the old Turkish-named build
Type: files; Name: "{app}\OyunCevirmeni.exe"

[Files]
Source: "..\dist\GameTranslatorAI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppTitle}"; Filename: "{app}\{#ExeName}"
Name: "{group}\{cm:UninstallProgram,{#AppTitle}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppTitle}"; Filename: "{app}\{#ExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#ExeName}"; Description: "{cm:LaunchProgram,{#AppTitle}}"; Flags: nowait postinstall skipifsilent
