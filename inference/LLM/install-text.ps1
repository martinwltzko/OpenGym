param([ValidateSet('fast-text-manifest.json','ministral-manifest.json','gemma-manifest.json','qwen-fast-manifest.json')][string]$Manifest = 'fast-text-manifest.json')
$ErrorActionPreference = 'Stop'
$FastRoot = $PSScriptRoot
$FastManifest = Get-Content (Join-Path $FastRoot $Manifest) -Raw | ConvertFrom-Json
$FastFile = $FastManifest.files[0]
$FastTarget = [IO.Path]::GetFullPath((Join-Path $FastRoot $FastFile.destination))
$FastProject = Split-Path (Split-Path $FastRoot)
if (!$FastTarget.StartsWith((Join-Path $FastProject 'models\'), [StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid model destination.' }
New-Item -ItemType Directory -Force -Path (Split-Path $FastTarget), (Join-Path $FastRoot 'logs') | Out-Null
if (!(Test-Path -LiteralPath (Join-Path $FastRoot 'runtime\llama-server.exe'))) {
    & (Join-Path $FastRoot 'install.ps1') -RuntimeOnly
    if (!$?) { throw 'The private llama.cpp runtime could not be installed.' }
}
$FastProxy = $null
try {
    if (!(Get-NetTCPConnection -LocalPort 8877 -State Listen -ErrorAction SilentlyContinue)) {
        $FastPython = Join-Path $FastProject 'inference\MOSS\runtime\cpython-3.12.14-windows-x86_64-none\python.exe'
        $FastProxy = Start-Process -FilePath $FastPython -ArgumentList @('-s','-u','download_proxy.py') -WorkingDirectory (Join-Path $FastProject 'inference\MOSS') -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $FastRoot 'logs\fast-limiter.log') -RedirectStandardError (Join-Path $FastRoot 'logs\fast-limiter-error.log')
        for ($FastAttempt=0; $FastAttempt -lt 50; $FastAttempt++) {
            if ($FastProxy.HasExited) { throw 'The shared download limiter could not start.' }
            if (Get-NetTCPConnection -LocalPort 8877 -State Listen -ErrorAction SilentlyContinue) { break }
            Start-Sleep -Milliseconds 200
        }
    }
    if (!(Test-Path -LiteralPath $FastTarget) -or (Get-Item -LiteralPath $FastTarget).Length -ne $FastFile.size) {
        $FastUrl = "https://huggingface.co/$($FastManifest.repository)/resolve/$($FastManifest.revision)/$($FastFile.name)"
        Write-Host "Downloading $($FastManifest.model); aggregate limit 8 MB/s. Interrupted downloads resume."
        & curl.exe --fail --location --retry 8 --retry-delay 3 --connect-timeout 120 --speed-time 180 --speed-limit 1024 --limit-rate 8000000 --proxy http://127.0.0.1:8877 --continue-at - --output "$FastTarget.part" $FastUrl
        if ($LASTEXITCODE -ne 0) { throw 'Download interrupted. Resume from Settings > Models.' }
        if ((Get-Item -LiteralPath "$FastTarget.part").Length -ne $FastFile.size) { throw 'Incomplete download.' }
        Move-Item -LiteralPath "$FastTarget.part" -Destination $FastTarget -Force
    }
    if ((Get-FileHash -LiteralPath $FastTarget -Algorithm SHA256).Hash.ToLowerInvariant() -ne $FastFile.sha256) { throw 'Model checksum mismatch.' }
    $FastLicense = if ($FastManifest.license_url) { $FastManifest.license_url } else { 'https://huggingface.co/LiquidAI/LFM2.5-1.2B-Instruct/resolve/main/LICENSE' }
    foreach ($FastDoc in @(@{name='MODEL-CARD.md';url="https://huggingface.co/$($FastManifest.repository)/resolve/$($FastManifest.revision)/README.md"}, @{name='LICENSE';url=$FastLicense})) {
        $FastDocTarget = Join-Path (Split-Path $FastTarget) $FastDoc.name
        & curl.exe --fail --location --retry 3 --limit-rate 8000000 --proxy http://127.0.0.1:8877 --output "$FastDocTarget.part" $FastDoc.url
        if ($LASTEXITCODE -ne 0) { throw 'Model license/card download failed.' }
        Move-Item -LiteralPath "$FastDocTarget.part" -Destination $FastDocTarget -Force
    }
    $FastReceipt = [IO.Path]::GetFullPath((Join-Path $FastRoot $FastManifest.receipt))
    New-Item -ItemType Directory -Force -Path (Split-Path $FastReceipt) | Out-Null
    @{model_sha256=$FastFile.sha256;verified_at=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json | Set-Content -LiteralPath $FastReceipt -Encoding UTF8
    Write-Host "$($FastManifest.model) installed and SHA-256 verified."
} finally {
    if ($FastProxy -and !$FastProxy.HasExited) { Stop-Process -Id $FastProxy.Id -ErrorAction SilentlyContinue }
}
