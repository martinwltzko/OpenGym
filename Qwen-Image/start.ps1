$ErrorActionPreference = 'Stop'
$QwenMossStart = Join-Path (Split-Path $PSScriptRoot -Parent) 'MOSS\start.ps1'
if (Test-Path -LiteralPath $QwenMossStart) {
    & $QwenMossStart
    exit $LASTEXITCODE
}
. (Join-Path $PSScriptRoot 'environment.ps1')
$QwenPython = Get-QwenPython
if (!$QwenPython) { throw 'Run Install.bat first.' }
Write-Host 'Opening Qwen Image Studio at http://127.0.0.1:7861'
Write-Host 'Keep this window open while editing images. Press Ctrl+C to stop.'
& $QwenPython -s -u app.py --browser
exit $LASTEXITCODE
