$ErrorActionPreference = 'Stop'
$version = 'v1.19.3'
$archive = Join-Path $PSScriptRoot 'cache/opencode-windows-x64-baseline.zip'
$runtime = Join-Path $PSScriptRoot 'runtime'
New-Item -ItemType Directory -Force (Split-Path $archive), $runtime | Out-Null
$url = "https://github.com/anomalyco/opencode/releases/download/$version/opencode-windows-x64-baseline.zip"
$expected = '0d59113484bfe8d6dc146fc981f5c33faa8318303c183711b7a9387060b289e8'
$OpenCodeLimiter = $null
try {
if (!(Test-Path -LiteralPath $archive) -or (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) {
    if (!(Get-NetTCPConnection -LocalPort 8877 -State Listen -ErrorAction SilentlyContinue)) {
        $OpenCodeBase = Join-Path (Split-Path $PSScriptRoot) 'MOSS'
        $OpenCodePython = Get-ChildItem -LiteralPath (Join-Path $OpenCodeBase 'runtime') -Directory | Where-Object { $_.Name -like 'cpython-3.12.*-windows-x86_64-none' -and !$_.LinkType } | Select-Object -First 1
        if (!$OpenCodePython) { throw 'Run Setup OpenGym first.' }
        $OpenCodeLimiter = Start-Process -FilePath (Join-Path $OpenCodePython.FullName 'python.exe') -ArgumentList @('-s','-u','download_proxy.py') -WorkingDirectory $OpenCodeBase -WindowStyle Hidden -PassThru
        for ($OpenCodeAttempt=0; $OpenCodeAttempt -lt 40; $OpenCodeAttempt++) {
            if ($OpenCodeLimiter.HasExited) { throw 'Download limiter failed.' }
            if (Get-NetTCPConnection -LocalPort 8877 -State Listen -ErrorAction SilentlyContinue) { break }
            Start-Sleep -Milliseconds 200
        }
    }
    & curl.exe --fail --location --retry 4 --limit-rate 8000000 --proxy http://127.0.0.1:8877 --output $archive $url
    if ($LASTEXITCODE -ne 0) { throw 'OpenCode download failed.' }
}
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'OpenCode checksum mismatch.' }
Expand-Archive -LiteralPath $archive -DestinationPath $runtime -Force
@{version=$version;sha256=$expected;source=$url} | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $PSScriptRoot 'installation-ready.json')
Write-Output "OpenCode $version installed locally."
} finally {
    if ($OpenCodeLimiter -and !$OpenCodeLimiter.HasExited) { Stop-Process -Id $OpenCodeLimiter.Id -ErrorAction SilentlyContinue }
}
