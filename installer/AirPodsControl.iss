; Inno Setup 6 script: per-user install, no administrator rights. Built by build.ps1 (looks for ISCC.exe in the usual
; places and in .tools\innosetup). Everything the app needs is inside: nothing is compiled on the user's PC.
; Driverless mode downloads Alpine Linux and its packages (incl. the MediaTek firmware package) the first time the user
; runs its setup; the WSL kernel itself ships here, without built-in firmware (see kernel/build-kernel.sh).
#ifndef AppVersion
  #define AppVersion "0.2.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\AirPodsControl-portable"
#endif

[Setup]
AppId={{6C5E1A52-8E0B-4E39-9E9B-3A4F2B1C7D11}
AppName=AirPods Control
AppVersion={#AppVersion}
AppVerName=AirPods Control {#AppVersion}
AppPublisher=AirPods Control (open source, MIT)
AppPublisherURL=https://github.com/leosieltief-sudo/AirPodsControlTool
AppSupportURL=https://github.com/leosieltief-sudo/AirPodsControlTool/issues
AppUpdatesURL=https://github.com/leosieltief-sudo/AirPodsControlTool/releases
DefaultDirName={localappdata}\Programs\AirPodsControl
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputBaseFilename=AirPodsControl-{#AppVersion}-setup
Compression=lzma2/max
SolidCompression=yes
SetupIconFile=..\src\AirPodsControl.App\Assets\app.ico
UninstallDisplayIcon={app}\AirPodsControl.exe
UninstallDisplayName=AirPods Control
LicenseFile=..\LICENSE
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ShowLanguageDialog=auto

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
en.Autostart=Start AirPods Control with Windows
ru.Autostart=Запускать AirPods Control вместе с Windows
en.DesktopIcon=Create a desktop shortcut
ru.DesktopIcon=Создать ярлык на рабочем столе
en.Launch=Launch AirPods Control
ru.Launch=Запустить AirPods Control

[Tasks]
Name: "autostart"; Description: "{cm:Autostart}"
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\AirPods Control"; Filename: "{app}\AirPodsControl.exe"
Name: "{autodesktop}\AirPods Control"; Filename: "{app}\AirPodsControl.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "AirPodsControl"; \
  ValueData: """{app}\AirPodsControl.exe"" --background"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\AirPodsControl.exe"; Description: "{cm:Launch}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/im AirPodsControl.exe /f"; Flags: runhidden; RunOnceId: "KillApp"

[UninstallDelete]
Type: filesandordirs; Name: "{userappdata}\AirPodsControl"
