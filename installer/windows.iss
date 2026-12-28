; Установщик для Windows (Inno Setup). Версию передаёт GitHub Actions.
#ifndef Version
  #define Version "0.0.0"
#endif

[Setup]
AppId={{6E0B7C52-3C8E-4B57-9C0B-5D1C4E0F7A21}
AppName=Steam Price Tracker
AppVersion={#Version}
AppPublisher=akkasis
AppPublisherURL=https://github.com/akkasis/steam-price-tracker
DefaultDirName={autopf}\Steam Price Tracker
DefaultGroupName=Steam Price Tracker
DisableProgramGroupPage=yes
; Ставится только для текущего пользователя, права администратора не нужны.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\SteamPriceTracker.exe
OutputDir=..\release
OutputBaseFilename=SteamPriceTracker-{#Version}-Windows-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; При обновлении убираем файлы прошлой версии.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\SteamPriceTracker\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Steam Price Tracker"; Filename: "{app}\SteamPriceTracker.exe"
Name: "{autodesktop}\Steam Price Tracker"; Filename: "{app}\SteamPriceTracker.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\SteamPriceTracker.exe"; Description: "{cm:LaunchProgram,Steam Price Tracker}"; Flags: nowait postinstall skipifsilent
