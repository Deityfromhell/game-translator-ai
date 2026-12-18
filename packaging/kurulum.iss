; Inno Setup kurulum betiği — derle:  iscc packaging\kurulum.iss
#define UygAdi "Oyun Çevirmeni"
#ifndef Surum
  #define Surum "1.0.0"
#endif
#define ExeAdi "OyunCevirmeni.exe"

[Setup]
AppId={{6F3C2E9A-8B41-4D7E-9C55-2A1B7E0F4D13}
AppName={#UygAdi}
AppVersion={#Surum}
AppPublisher={#UygAdi}
DefaultDirName={autopf}\Oyun Cevirmeni
DefaultGroupName={#UygAdi}
DisableProgramGroupPage=yes
OutputDir=..\dist\kurulum
OutputBaseFilename=OyunCevirmeni-Kurulum-{#Surum}
SetupIconFile=..\assets\ikon.ico
UninstallDisplayIcon={app}\{#ExeAdi}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "masaustu"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\OyunCevirmeni\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#UygAdi}"; Filename: "{app}\{#ExeAdi}"
Name: "{group}\{cm:UninstallProgram,{#UygAdi}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#UygAdi}"; Filename: "{app}\{#ExeAdi}"; Tasks: masaustu

[Run]
Filename: "{app}\{#ExeAdi}"; Description: "{cm:LaunchProgram,{#UygAdi}}"; Flags: nowait postinstall skipifsilent
