param([switch]$ModelsOnly, [switch]$RuntimeOnly)
$ErrorActionPreference = 'Stop'
$LlmRoot = $PSScriptRoot
$LlmWeights = Join-Path (Split-Path (Split-Path $LlmRoot)) 'models\Qwen'
New-Item -ItemType Directory -Force -Path "$LlmRoot\cache", "$LlmRoot\logs", "$LlmRoot\runtime", $LlmWeights | Out-Null
$LlmManifest = Get-Content "$LlmRoot\model-manifest.json" -Raw | ConvertFrom-Json
$LlmProxy = $null
$LlmPython = Join-Path (Split-Path $LlmRoot) 'MOSS\runtime\cpython-3.12.14-windows-x86_64-none\python.exe'
try {
    if (!(Get-NetTCPConnection -LocalPort 8877 -State Listen -ErrorAction SilentlyContinue)) {
        if (!(Test-Path -LiteralPath $LlmPython)) { throw 'Install MOSS first to provide the private download limiter.' }
        $LlmProxy = Start-Process -FilePath $LlmPython -ArgumentList @('-s','-u','download_proxy.py') -WorkingDirectory (Join-Path (Split-Path $LlmRoot) 'MOSS') -WindowStyle Hidden -PassThru -RedirectStandardOutput "$LlmRoot\logs\limiter.log" -RedirectStandardError "$LlmRoot\logs\limiter-error.log"
        for ($LlmAttempt=0; $LlmAttempt -lt 40; $LlmAttempt++) {
            if ($LlmProxy.HasExited) { throw 'Download limiter could not start.' }
            if (Get-NetTCPConnection -LocalPort 8877 -State Listen -ErrorAction SilentlyContinue) { break }
            Start-Sleep -Milliseconds 200
        }
    }
    $LlmFiles = if ($RuntimeOnly) { $LlmManifest.files | Where-Object {!$_.name.EndsWith('.gguf')} } elseif ($ModelsOnly) { $LlmManifest.files | Where-Object {$_.name.EndsWith('.gguf')} } else { $LlmManifest.files }
    foreach ($LlmFile in $LlmFiles) {
        $LlmTarget = Join-Path $LlmRoot $LlmFile.destination
        if (!(Test-Path -LiteralPath $LlmTarget) -or (Get-Item -LiteralPath $LlmTarget).Length -ne $LlmFile.size) {
            Write-Host "Downloading $($LlmFile.name), shared limit 8 MB/s. Interrupted downloads resume."
            for ($LlmTransferAttempt=0; $LlmTransferAttempt -lt 12; $LlmTransferAttempt++) {
                & curl.exe --fail --location --retry 3 --retry-delay 3 --connect-timeout 120 --speed-time 180 --speed-limit 1024 --limit-rate 8000000 --proxy http://127.0.0.1:8877 --continue-at - --output "$LlmTarget.part" $LlmFile.url
                if ($LASTEXITCODE -eq 0) { break }
                if ($LlmTransferAttempt -eq 11) { throw "Download interrupted: $($LlmFile.name). Resume from Settings > Models." }
                Write-Host 'Transfer interrupted. Resuming the bytes already saved, with the same bandwidth limit.'
                Start-Sleep -Seconds 3
            }
            if ((Get-Item -LiteralPath "$LlmTarget.part").Length -ne $LlmFile.size) { throw 'Incomplete download.' }
            Move-Item -LiteralPath "$LlmTarget.part" -Destination $LlmTarget -Force
        }
        Write-Host "Verifying $($LlmFile.name)..."
        $LlmHasher = [Security.Cryptography.SHA256]::Create()
        $LlmStream = [IO.File]::OpenRead($LlmTarget)
        try { $LlmHash = [BitConverter]::ToString($LlmHasher.ComputeHash($LlmStream)).Replace('-','').ToLowerInvariant() }
        finally { $LlmStream.Dispose(); $LlmHasher.Dispose() }
        if ($LlmHash -ne $LlmFile.sha256) { throw "Checksum mismatch: $LlmTarget" }
        if ($LlmTarget.EndsWith('.zip')) {
            Add-Type -AssemblyName System.IO.Compression.FileSystem
            $LlmArchive = [IO.Compression.ZipFile]::OpenRead($LlmTarget)
            try {
                foreach ($LlmEntry in $LlmArchive.Entries) {
                    $LlmExtract = [IO.Path]::GetFullPath((Join-Path "$LlmRoot\runtime" $LlmEntry.FullName))
                    if (!$LlmExtract.StartsWith("$LlmRoot\runtime\", [StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid archive path.' }
                    if (!$LlmEntry.Name) { [IO.Directory]::CreateDirectory($LlmExtract) | Out-Null; continue }
                    [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($LlmExtract)) | Out-Null
                    [IO.Compression.ZipFileExtensions]::ExtractToFile($LlmEntry, $LlmExtract, $true)
                }
            } finally { $LlmArchive.Dispose() }
        }
    }
    foreach ($LlmLicense in @(
        @{url='https://huggingface.co/Qwen/Qwen3.8-27B/resolve/1d4bf0f2ff6012fd82039f2fa52739d0dd7c60c0/LICENSE';target='..\..\models\Qwen\LICENSE'},
        @{url='https://raw.githubusercontent.com/ggml-org/llama.cpp/b11786/LICENSE';target='runtime\LICENSE-llama.cpp'},
        @{url="https://huggingface.co/$($LlmManifest.repository)/resolve/$($LlmManifest.revision)/README.md";target='..\..\models\Qwen\MODEL-CARD.md';refresh=$true}
    )) {
        $LlmLicensePath = Join-Path $LlmRoot $LlmLicense.target
        if ($LlmLicense.refresh -or !(Test-Path -LiteralPath $LlmLicensePath)) {
            & curl.exe --fail --location --retry 5 --connect-timeout 120 --limit-rate 8000000 --proxy http://127.0.0.1:8877 --output "$LlmLicensePath.part" $LlmLicense.url
            if ($LASTEXITCODE -ne 0) { throw 'Could not download the upstream license. Resume from Settings > Models.' }
            Move-Item -LiteralPath "$LlmLicensePath.part" -Destination $LlmLicensePath -Force
        }
    }
    if (!$RuntimeOnly) {
        $LlmModelFile = $LlmManifest.files | Where-Object {$_.name.EndsWith('.gguf')} | Select-Object -First 1
        $LlmReady = @{model=$LlmManifest.model; model_sha256=$LlmModelFile.sha256; engine=$LlmManifest.engine; verified_at=[DateTime]::UtcNow.ToString('o')} | ConvertTo-Json
        [IO.File]::WriteAllText((Join-Path $LlmRoot 'installation-ready.json'), $LlmReady, [Text.UTF8Encoding]::new($false))
    }
    Write-Host 'Local LLM installation complete. Start OpenGym to chat.'
} finally {
    if ($LlmProxy -and !$LlmProxy.HasExited) { Stop-Process -Id $LlmProxy.Id -ErrorAction SilentlyContinue }
}
