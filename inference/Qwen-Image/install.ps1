param([switch]$Uncensored)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'environment.ps1')
Start-Transcript -Path (Join-Path $QwenRoot 'logs\install.log') -Append | Out-Null
$QwenProxyProcess = $null
$QwenOldProxy = @{}
try {
    $QwenUv = Join-Path $QwenRoot 'tools\uv.exe'
    $QwenMoss = Join-Path (Split-Path $QwenRoot -Parent) 'MOSS'
    if (!(Test-Path -LiteralPath $QwenUv)) {
        $QwenExistingUv = Join-Path $QwenMoss 'tools\uv.exe'
        if (!(Test-Path -LiteralPath $QwenExistingUv)) { throw 'Copy the bundled tools/uv.exe into this folder first.' }
        Copy-Item -LiteralPath $QwenExistingUv -Destination $QwenUv
    }
    $QwenPython = Get-QwenPython
    if (!$QwenPython) {
        # Reuse only the existing standalone Python interpreter, never MOSS packages or settings.
        $QwenBase = Get-ChildItem -LiteralPath (Join-Path $QwenMoss 'runtime') -Directory |
            Where-Object { $_.Name -like 'cpython-3.12.*-windows-x86_64-none' -and !$_.LinkType } | Select-Object -First 1
        if (!$QwenBase) { throw 'Bundled Python is missing. Restore the runtime directory from this installation.' }
        $QwenTarget = Join-Path $QwenRoot ('runtime\' + $QwenBase.Name)
        & (Join-Path $QwenBase.FullName 'python.exe') -s -c "import shutil,sys;shutil.copytree(sys.argv[1],sys.argv[2],ignore=shutil.ignore_patterns('site-packages','__pycache__'),dirs_exist_ok=True)" $QwenBase.FullName $QwenTarget
        if ($LASTEXITCODE -ne 0) { throw 'Could not copy the private Python runtime.' }
        $QwenPython = Get-QwenPython
    }
    $QwenProxyProcess = Start-Process -FilePath $QwenPython -ArgumentList @('-s','-u','download_proxy.py') -WorkingDirectory $QwenRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $QwenRoot 'logs\download-proxy.log') -RedirectStandardError (Join-Path $QwenRoot 'logs\download-proxy-error.log')
    Start-Sleep -Seconds 2
    if ($QwenProxyProcess.HasExited) { throw 'The download limiter could not start. Check logs/download-proxy-error.log; run only one installer at a time.' }
    foreach ($QwenName in @('HTTPS_PROXY','HTTP_PROXY','ALL_PROXY','NO_PROXY')) {
        $QwenOldProxy[$QwenName] = [Environment]::GetEnvironmentVariable($QwenName, 'Process')
    }
    $env:HTTPS_PROXY = 'http://127.0.0.1:8877'
    $env:HTTP_PROXY = $env:HTTPS_PROXY
    $env:ALL_PROXY = $env:HTTPS_PROXY
    $env:NO_PROXY = '127.0.0.1,localhost'
    $env:HF_HUB_DISABLE_XET = '1'
    $QwenArgs = @(if ($Uncensored) { '--uncensored' })
    & $QwenPython -s -u (Join-Path $QwenRoot 'download_models.py') @QwenArgs
    if ($LASTEXITCODE -ne 0) { throw 'Model download failed; resume from Settings > Models.' }
    if (Test-Path -LiteralPath (Join-Path $QwenRoot 'requirements.lock.txt')) {
        & $QwenUv pip install --python $QwenPython --break-system-packages --link-mode copy -r (Join-Path $QwenRoot 'requirements.lock.txt')
    } else {
        & $QwenUv pip install --python $QwenPython --break-system-packages --link-mode copy 'torch @ https://download-r2.pytorch.org/whl/cu130/torch-2.14.1%2Bcu130-cp312-cp312-win_amd64.whl#sha256=0a09031e93632d14ef49553acd6211ece3ae9cdc0969a369b8c24e3cc4d15be9' 'torchvision @ https://download-r2.pytorch.org/whl/cu130/torchvision-0.29.1%2Bcu130-cp312-cp312-win_amd64.whl#sha256=14d3195e5e657fef46d08de0d3470da03a983fa383d8aa279e36e47e95d991c6'
        if ($LASTEXITCODE -ne 0) { throw 'CUDA package installation failed.' }
        & $QwenUv pip install --python $QwenPython --break-system-packages --link-mode copy -r (Join-Path $QwenRoot 'source\ComfyUI\requirements.txt') 'gradio==6.30.0' 'pillow-heif==1.8.1'
    }
    if ($LASTEXITCODE -ne 0) { throw 'Package installation failed.' }
    & $QwenUv pip check --python $QwenPython
    if ($LASTEXITCODE -ne 0) { throw 'The installed packages have incompatible dependencies.' }
    & $QwenPython -s -u (Join-Path $QwenRoot 'diagnose.py') @QwenArgs
    if ($LASTEXITCODE -ne 0) { throw 'The installation check failed. See logs/install.log.' }
    Write-Output 'Installation complete. Start Qwen Image.bat opens the image editor.'
} finally {
    if ($QwenProxyProcess -and !$QwenProxyProcess.HasExited) { Stop-Process -Id $QwenProxyProcess.Id }
    foreach ($QwenName in $QwenOldProxy.Keys) { [Environment]::SetEnvironmentVariable($QwenName, $QwenOldProxy[$QwenName], 'Process') }
    Stop-Transcript | Out-Null
}
