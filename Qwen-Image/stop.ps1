$ErrorActionPreference = 'Stop'
$QwenMossStop = Join-Path (Split-Path $PSScriptRoot -Parent) 'MOSS\stop.ps1'
if (Test-Path -LiteralPath $QwenMossStop) { & $QwenMossStop }
$QwenRoot = $PSScriptRoot
$QwenProcesses = Get-CimInstance Win32_Process | Where-Object {
    $_.ExecutablePath -like "$QwenRoot\runtime\*\python.exe" -and
    $_.CommandLine -match '\b(app|engine_boot)\.py(\s|"|$)'
}
foreach ($QwenProcess in $QwenProcesses) { Stop-Process -Id $QwenProcess.ProcessId }
Write-Host 'Qwen Image Studio stopped.'
