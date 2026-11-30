; Optional installer for the verified Windows executable; run Inno Setup on Windows.
[Setup]
AppId={{D5DB5521-4C4F-4742-A027-CEA61E2878BD}
AppName=Esnafci
AppVersion=0.22.1-rc3
AppPublisher=TrickyBogard
DefaultDirName={localappdata}\Programs\Esnafci
DefaultGroupName=Esnafci
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Esnafci-Setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\Esnafci.exe
LicenseFile=..\LICENSE

[Files]
Source: "..\dist\Esnafci.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\licenses\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Esnafci"; Filename: "{app}\Esnafci.exe"
Name: "{group}\Esnafci Demo"; Filename: "{app}\Esnafci.exe"; Parameters: "--demo"
