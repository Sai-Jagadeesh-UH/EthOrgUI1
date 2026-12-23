param([Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
# Windows PowerShell must not autoload the runner's PowerShell 7 modules.
Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security') -Force
New-Item -ItemType Directory -Path (Split-Path $Destination) -Force | Out-Null
Invoke-WebRequest -Uri 'https://go.microsoft.com/fwlink/?linkid=2124701' -OutFile $Destination
$signature = Get-AuthenticodeSignature -FilePath $Destination
if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'O=Microsoft Corporation') {
    Remove-Item -LiteralPath $Destination -Force
    throw 'WebView2 runtime does not have a valid Microsoft signature'
}
