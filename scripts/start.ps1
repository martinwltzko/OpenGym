$ErrorActionPreference = 'Stop'
$OpenGymRoot = Split-Path -Parent $PSScriptRoot
$OpenGymDesktop = Join-Path $OpenGymRoot 'OpenGym.exe'
if (!(Test-Path -LiteralPath $OpenGymDesktop)) {
    throw 'OpenGym.exe is missing. Run scripts\Setup.ps1 first.'
}
Start-Process -FilePath $OpenGymDesktop -ArgumentList '--open' -WorkingDirectory $OpenGymRoot -WindowStyle Hidden
