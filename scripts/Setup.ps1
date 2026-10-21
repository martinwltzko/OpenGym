param([switch]$CheckOnly, [switch]$NoStart)
$ErrorActionPreference = 'Stop'
$SetupRoot = Split-Path -Parent $PSScriptRoot
& (Join-Path $PSScriptRoot 'bootstrap.ps1') -CheckOnly:$CheckOnly
if ($CheckOnly) { return }
& (Join-Path $SetupRoot 'inference\MOSS\install.ps1') -RuntimeOnly
if (!$?) { throw 'OpenGym runtime setup failed.' }
Set-Location -LiteralPath $SetupRoot
& (Join-Path $PSScriptRoot 'build-desktop.ps1')
if (!$?) { throw 'OpenGym desktop build failed.' }
Write-Host 'OpenGym is ready. Install local models from Settings > Models.' -ForegroundColor Green
if (!$NoStart) {
    Start-Process -FilePath (Join-Path $SetupRoot 'OpenGym.exe') -ArgumentList '--open' -WorkingDirectory $SetupRoot -WindowStyle Hidden
}
