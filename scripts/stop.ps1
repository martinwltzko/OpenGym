$ErrorActionPreference = 'Stop'
$OpenGymRoot = Split-Path -Parent $PSScriptRoot
$OpenGymDesktop = Join-Path $OpenGymRoot 'OpenGym.exe'
$OpenGymTrays = @(Get-CimInstance Win32_Process -Filter "Name='OpenGym.exe'" | Where-Object { $_.ExecutablePath -eq $OpenGymDesktop })
if ($OpenGymTrays.Count) {
    Start-Process -FilePath $OpenGymDesktop -ArgumentList '--quit' -WindowStyle Hidden -Wait
    foreach ($OpenGymTray in $OpenGymTrays) {
        $OpenGymWaiting = Get-Process -Id $OpenGymTray.ProcessId -ErrorAction SilentlyContinue
        if ($OpenGymWaiting -and !$OpenGymWaiting.WaitForExit(30000)) {
            Stop-Process -Id $OpenGymTray.ProcessId -ErrorAction SilentlyContinue
        }
    }
}
$OpenGymPythonRoot = Join-Path $OpenGymRoot 'inference\MOSS\runtime'
$OpenGymServers = Get-CimInstance Win32_Process | Where-Object {
    $_.ExecutablePath -like "$OpenGymPythonRoot\*\python.exe" -and
    $_.CommandLine -match '\b(app|serve|backend|server|run)\.py(\s|"|$)'
}
foreach ($OpenGymServer in $OpenGymServers) { Stop-Process -Id $OpenGymServer.ProcessId -ErrorAction SilentlyContinue }
if ($OpenGymServers -or $OpenGymTrays.Count) { Write-Host 'OpenGym stopped.' } else { Write-Host 'OpenGym is not running.' }
