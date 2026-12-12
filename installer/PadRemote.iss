; PadRemote Inno Setup installer. Generated for the padstudio/PadRemote onedir build.
; Elevated mode and Start-with-Windows are optional and off by default.
#define AppName "PadRemote"
#define AppVersion "2.0"
#define AppPublisher "PadRemote"

[Setup]
AppId={{B5A8D1D7-0A12-4AC9-8F1E-1A4C9D0E6F31}}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\PadRemote
DefaultGroupName=PadRemote
OutputDir=dist-installer
OutputBaseFilename=PadRemote-Setup
Compression=lzma
SolidCompression=yes
DisableProgramGroupPage=yes

[Files]
Source: "..\server\dist\PadRemote\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\PadRemote"; Filename: "{app}\PadRemote.exe"; Parameters: "--tray"

[Tasks]
Name: "autostart"; Description: "Start PadRemote at logon"; GroupDescription: "Startup options:"
Name: "elevated"; Description: "Create an elevated startup task (optional)"; GroupDescription: "Privileges:"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "PadRemote"; ValueData: """{app}\PadRemote.exe"" --tray"; Tasks: autostart

[Run]
Filename: "schtasks.exe"; Parameters: "/Create /F /TN ""PadRemoteElevated"" /SC ONLOGON /RL HIGHEST /TR """"{app}\PadRemote.exe"" --tray"""; Flags: runhidden waituntilterminated; Tasks: elevated

[UninstallRun]
Filename: "schtasks.exe"; Parameters: "/Delete /F /TN ""PadRemoteElevated"""; Flags: runhidden; RunOnceId: "delete elevated task"
