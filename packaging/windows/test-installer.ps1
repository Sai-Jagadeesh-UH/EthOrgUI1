param([Parameter(Mandatory=$true)][string]$Installer)
$ErrorActionPreference = 'Stop'
$root = Join-Path $env:RUNNER_TEMP ('ethorg-install-' + [Guid]::NewGuid().ToString('N'))
$install = Join-Path $root 'program'
$report = Join-Path $root 'window.json'
New-Item -ItemType Directory -Path $root -Force | Out-Null
$setup = Start-Process -FilePath $Installer -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-',"/DIR=`"$install`"" -Wait -PassThru
if ($setup.ExitCode -ne 0) { throw "Installer failed: $($setup.ExitCode)" }
$previousPath = $env:PATH
try {
    $env:ETHORG_DATABASE = Join-Path $root 'data\ethorg.sqlite3'
    $env:ETHORG_KEY_FILE = Join-Path $root 'data\keys.json'
    $env:ETHORG_ARCHIVE_DIR = Join-Path $root 'data\archive'
    $env:PATH = "$env:SystemRoot\System32;$env:SystemRoot\System32\WindowsPowerShell\v1.0"
    $probe = Start-Process -FilePath (Join-Path $install 'EthORG.exe') -ArgumentList '--self-test',"`"$root\runtime.json`"" -Wait -PassThru
    if ($probe.ExitCode -ne 0) { throw 'Installed runtime self-test failed' }
    $runtime = Get-Content (Join-Path $root 'runtime.json') -Raw | ConvertFrom-Json
    if (-not $runtime.frozen -or $runtime.status -ne 'ok') { throw 'Installed runtime is not self-contained' }
    $process = Start-Process -FilePath (Join-Path $install 'EthORG.exe') -ArgumentList '--smoke-desktop',"`"$report`"" -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw 'Native window probe failed' }
    $result = Get-Content $report -Raw | ConvertFrom-Json
    if (-not $result.native_window_loaded) { throw 'Native window did not load' }
} finally {
    $env:PATH = $previousPath
}
