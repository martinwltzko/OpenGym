param([switch]$CheckOnly, [switch]$NoStart)
$ErrorActionPreference = 'Stop'
$SetupRoot = $PSScriptRoot
& (Join-Path $SetupRoot 'bootstrap.ps1') -CheckOnly:$CheckOnly
if ($CheckOnly) { return }
& (Join-Path $SetupRoot 'MOSS\install.ps1') -RuntimeOnly
if (!$?) { throw 'OpenGym runtime setup failed.' }
Set-Location -LiteralPath $SetupRoot
& (Join-Path $SetupRoot 'build-desktop.ps1')
if (!$?) { throw 'OpenGym desktop build failed.' }
Write-Host 'OpenGym is ready. Install local models from Settings > Models.' -ForegroundColor Green
if (!$NoStart) {
    Start-Process -FilePath (Join-Path $SetupRoot 'OpenGym.exe') -ArgumentList '--open' -WorkingDirectory $SetupRoot -WindowStyle Hidden
}
