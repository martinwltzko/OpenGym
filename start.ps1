$ErrorActionPreference = 'Stop'
$OpenGymDesktop = Join-Path $PSScriptRoot 'OpenGym.exe'
if (Test-Path -LiteralPath $OpenGymDesktop) {
    Start-Process -FilePath $OpenGymDesktop -ArgumentList '--open' -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
    exit 0
}
. "$PSScriptRoot\MOSS\environment.ps1"
$MossPython = Get-MossPython
if (!$MossPython) { throw 'Local Python is missing. Run MOSS/Install.bat first.' }
$MossUrl = 'http://127.0.0.1:7861'
try {
    Write-Host 'Connecting Tailscale and enabling phone access...'
    & "$PSScriptRoot\MOSS\tailscale.ps1"
} catch {
    Write-Warning "Tailscale phone access could not be enabled: $($_.Exception.Message)"
    Write-Warning "OpenGym will still open locally at $MossUrl. Reopen Start OpenGym after connecting Tailscale to retry."
}
try {
    $MossExisting = Invoke-RestMethod -Uri "$MossUrl/studio-health" -TimeoutSec 2
    if ($MossExisting.service -eq 'moss-studio-flask') {
        Start-Process $MossUrl
        Write-Host 'OpenGym is already running.'
        exit 0
    }
    throw 'Port 7861 is occupied by another application. Close it before starting OpenGym.'
} catch {
    if ($_.Exception.Message -like 'Port 7861*') { throw }
}
Write-Host "Opening OpenGym at $MossUrl"
Write-Host 'Keep this window open while using OpenGym. Press Ctrl+C to stop.'
& $MossPython -s -u "$PSScriptRoot\run.py" --browser
exit $LASTEXITCODE
