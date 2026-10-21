param([switch]$RuntimeOnly)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\environment.ps1"
Start-Transcript -Path (Join-Path $MossRoot 'logs\install.log') -Append | Out-Null
$MossProxyProcess = $null
$MossOldProxy = @{ HTTPS_PROXY=$env:HTTPS_PROXY; HTTP_PROXY=$env:HTTP_PROXY; ALL_PROXY=$env:ALL_PROXY; NO_PROXY=$env:NO_PROXY }
try {
    $MossUv = Join-Path $MossRoot 'tools\uv.exe'
    if (!(Test-Path -LiteralPath $MossUv) -or !(Get-MossPython)) {
        & (Join-Path (Split-Path (Split-Path $MossRoot -Parent) -Parent) 'scripts\bootstrap.ps1')
    }
    $MossPython = Get-MossPython
    if (!(Test-Path -LiteralPath $MossUv) -or !$MossPython) { throw 'Private runtime bootstrap failed.' }
    $MossBundledSource = Join-Path (Split-Path (Split-Path $MossRoot -Parent) -Parent) 'app\models\moss_source'
    if (!(Test-Path -LiteralPath (Join-Path $MossBundledSource 'inference_runtime.py'))) {
        throw 'The bundled source directory is missing. Restore it from the MOSS folder you received.'
    }
    # One shared cap covers both the package manager and Hugging Face downloads.
    $MossProxyProcess = Start-Process -FilePath $MossPython -ArgumentList @('-s', '-u', 'download_proxy.py') `
        -WorkingDirectory $MossRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $MossRoot 'logs\download-proxy.log') `
        -RedirectStandardError (Join-Path $MossRoot 'logs\download-proxy-error.log')
    $MossProxyReady = $false
    for ($MossAttempt = 0; $MossAttempt -lt 30; $MossAttempt++) {
        if ($MossProxyProcess.HasExited) { throw 'Download limiter failed to start. See logs\download-proxy-error.log.' }
        if ((Get-Content (Join-Path $MossRoot 'logs\download-proxy.log') -Raw -ErrorAction SilentlyContinue) -like '*Download limiter ready*') { $MossProxyReady = $true; break }
        Start-Sleep -Milliseconds 200
    }
    if (!$MossProxyReady) { throw 'Download limiter did not become ready.' }
    $env:HTTPS_PROXY = 'http://127.0.0.1:8877'
    $env:HTTP_PROXY = $env:HTTPS_PROXY
    $env:ALL_PROXY = $env:HTTPS_PROXY
    $env:NO_PROXY = '127.0.0.1,localhost'
    $env:HF_HUB_DISABLE_XET = '1'
    $MossSettings = Get-Content (Join-Path $MossRoot 'download-settings.json') -Raw | ConvertFrom-Json
    Write-Host ('Shared download limit: ' + $MossSettings.max_megabytes_per_second + ' MB/s. Change download-settings.json to adjust it.')
    Write-Host 'Installing the private Python packages and NVIDIA CUDA runtime...'
    $MossLock = Join-Path $MossRoot 'requirements.lock.txt'
    if (Test-Path -LiteralPath $MossLock) {
        & $MossUv pip install --python $MossPython --break-system-packages --link-mode copy -r $MossLock
    } else {
        & $MossUv pip install --python $MossPython --break-system-packages --link-mode copy `
            'https://download.pytorch.org/whl/cu128/torch-2.9.1%2Bcu128-cp312-cp312-win_amd64.whl' "$MossBundledSource[ui]" 'pillow-heif==1.8.1' 'websocket-client==1.9.2'
    }
    if ($LASTEXITCODE -ne 0) { throw 'Package installation failed. Check your internet connection and run scripts/Setup.ps1 again.' }
    if (!$RuntimeOnly) {
        & $MossPython -s -u download_model.py
        if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Resume from Settings > Models.' }
        & $MossPython -s diagnose.py
        if ($LASTEXITCODE -ne 0) { throw 'The installation checks failed. See the messages above.' }
    } else {
        & $MossPython -s -c 'import torch,gradio,flask,waitress,psutil,requests;print("OpenGym runtime ready")'
        if ($LASTEXITCODE -ne 0) { throw 'OpenGym runtime checks failed.' }
    }
    Write-Host 'Installation complete. Open OpenGym.exe in the root folder.' -ForegroundColor Green
} finally {
    if ($MossProxyProcess -and !$MossProxyProcess.HasExited) { Stop-Process -Id $MossProxyProcess.Id -ErrorAction SilentlyContinue }
    foreach ($MossKey in $MossOldProxy.Keys) { Set-Item -Path "Env:$MossKey" -Value $MossOldProxy[$MossKey] }
    Stop-Transcript | Out-Null
}
