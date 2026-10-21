param([Parameter(Mandatory=$true)][string]$Source)
$ErrorActionPreference = 'Stop'
$VoiceSource = (Resolve-Path -LiteralPath $Source).Path
$VoiceRoot = $PSScriptRoot
$VoiceHomeLine = Get-Content -LiteralPath "$VoiceSource\.venv\pyvenv.cfg" | Where-Object {$_ -like 'home = *'} | Select-Object -First 1
$VoicePythonHome = $VoiceHomeLine.Substring(7).Trim()
if (!(Test-Path -LiteralPath "$VoicePythonHome\python.exe")) { throw 'Existing TTS base Python is missing.' }
New-Item -ItemType Directory -Force -Path "$VoiceRoot\runtime", "$VoiceRoot\models", "$VoiceRoot\logs", "$VoiceRoot\cache" | Out-Null
foreach ($VoiceCopy in @(
    @{source=$VoicePythonHome;target="$VoiceRoot\runtime"},
    @{source="$VoiceSource\.venv\Lib\site-packages";target="$VoiceRoot\runtime\Lib\site-packages"},
    @{source="$VoiceSource\models";target="$VoiceRoot\models"}
)) {
    Write-Host "Copying $($VoiceCopy.source) into OpenWeights..."
    & robocopy.exe $VoiceCopy.source $VoiceCopy.target /E /COPY:DAT /DCOPY:DAT /XJ /R:1 /W:1 /MT:1 /NFL /NDL /NP /NJH /NJS
    if ($LASTEXITCODE -gt 7) { throw 'Could not copy the existing TTS installation.' }
}
$VoiceSox = Get-ChildItem -Path "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\ChrisBagwell.SoX*\sox-*\sox.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
if ($VoiceSox) {
    & robocopy.exe $VoiceSox.DirectoryName "$VoiceRoot\tools\sox" /E /COPY:DAT /XJ /R:1 /W:1 /NFL /NDL /NP /NJH /NJS
    if ($LASTEXITCODE -gt 7) { throw 'Could not copy the local SoX tools.' }
}
$VoiceFfmpeg = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
if ($VoiceFfmpeg) {
    New-Item -ItemType Directory -Force -Path "$VoiceRoot\tools\ffmpeg" | Out-Null
    Copy-Item -LiteralPath $VoiceFfmpeg.Source -Destination "$VoiceRoot\tools\ffmpeg\ffmpeg.exe" -Force
    $VoiceFfmpegDistribution = Split-Path (Split-Path $VoiceFfmpeg.Source)
    Get-ChildItem -LiteralPath $VoiceFfmpegDistribution -File | Where-Object {$_.Name -match 'LICENSE|COPYING|README'} | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination "$VoiceRoot\tools\ffmpeg\$($_.Name)" -Force
    }
}
& "$VoiceRoot\runtime\python.exe" -s -c "import sys, torch, qwen_tts, soundfile; print(sys.executable); print(torch.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'The copied TTS runtime did not pass its import check.' }
Write-Host 'TTS is now self-contained inside OpenWeights/TTS. Original project unchanged.'
exit 0
