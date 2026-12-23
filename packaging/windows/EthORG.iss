#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
[Setup]
AppId={{C085E9A2-3772-4818-B782-6D283179BDB7}
AppName=EthORG
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\EthORG
DefaultGroupName=EthORG
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19045
OutputDir={#OutputDirectory}
OutputBaseFilename=EthORG-{#AppVersion}-windows-x64-setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\EthORG.exe
CloseApplications=yes

[Files]
Source: "{#DistributionDirectory}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#RuntimeInstaller}"; Flags: dontcopy

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Icons]
Name: "{userprograms}\EthORG"; Filename: "{app}\EthORG.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\EthORG"; Filename: "{app}\EthORG.exe"; Tasks: desktopicon; WorkingDir: "{app}"

[Run]
Filename: "{app}\EthORG.exe"; Description: "Open EthORG"; Flags: nowait postinstall skipifsilent

[Code]
function HasWebView2: Boolean;
var Version: String;
begin
  Result := (RegQueryStringValue(HKLM32, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'))
    or (RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var ExitCode: Integer;
begin
  Result := '';
  if not HasWebView2 then begin
    ExtractTemporaryFile('MicrosoftEdgeWebView2RuntimeInstallerX64.exe');
    if not Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebView2RuntimeInstallerX64.exe'), '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, ExitCode) then
      Result := 'Could not start the required WebView2 runtime installer.'
    else if (ExitCode <> 0) and (ExitCode <> 3010) then
      Result := 'WebView2 installation failed. Restore the runtime and retry.';
    if ExitCode = 3010 then NeedsRestart := True;
  end;
end;
