param([switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$BootstrapRoot = Split-Path -Parent $PSScriptRoot
$BootstrapManifest = Get-Content -LiteralPath (Join-Path $BootstrapRoot 'config\bootstrap.json') -Raw | ConvertFrom-Json
if (![Environment]::Is64BitOperatingSystem) { throw 'OpenGym requires 64-bit Windows.' }
foreach ($BootstrapTool in @('curl.exe', 'tar.exe')) {
    if (!(Get-Command $BootstrapTool -ErrorAction SilentlyContinue)) { throw "$BootstrapTool is required (Windows 10/11)." }
}
foreach ($BootstrapDownload in $BootstrapManifest.downloads) {
    if ($BootstrapDownload.sha256 -notmatch '^[a-f0-9]{64}$' -or $BootstrapDownload.url -notlike 'https://github.com/*') {
        throw 'Invalid pinned bootstrap download.'
    }
}
if ($CheckOnly) { Write-Host 'Windows prerequisites and pinned bootstrap manifest OK.'; return }
$BootstrapCache = Join-Path $BootstrapRoot 'inference\MOSS\cache\bootstrap'
$BootstrapTools = Join-Path $BootstrapRoot 'inference\MOSS\tools'
$BootstrapPython = Join-Path $BootstrapRoot ('inference\MOSS\runtime\' + $BootstrapManifest.python_directory)
New-Item -ItemType Directory -Force -Path $BootstrapCache, $BootstrapTools, $BootstrapPython | Out-Null
foreach ($BootstrapDownload in $BootstrapManifest.downloads) {
    $BootstrapTarget = if ($BootstrapDownload.id -eq 'uv') { Join-Path $BootstrapTools 'uv.exe' } else { Join-Path $BootstrapPython 'python.exe' }
    if (Test-Path -LiteralPath $BootstrapTarget) { continue }
    $BootstrapArchive = Join-Path $BootstrapCache $BootstrapDownload.filename
    if (!(Test-Path -LiteralPath $BootstrapArchive)) {
        Write-Host "Downloading private $($BootstrapDownload.id), maximum 8 MB/s..."
        & curl.exe --fail --location --retry 5 --connect-timeout 120 --limit-rate 8000000 --continue-at - --output "$BootstrapArchive.part" $BootstrapDownload.url
        if ($LASTEXITCODE -ne 0) { throw 'Bootstrap download interrupted. Run Setup OpenGym again to resume.' }
        if ((Get-FileHash -LiteralPath "$BootstrapArchive.part" -Algorithm SHA256).Hash.ToLowerInvariant() -ne $BootstrapDownload.sha256) { throw 'Bootstrap checksum mismatch.' }
        Move-Item -LiteralPath "$BootstrapArchive.part" -Destination $BootstrapArchive
    }
    if ((Get-FileHash -LiteralPath $BootstrapArchive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $BootstrapDownload.sha256) { throw 'Bootstrap archive checksum mismatch.' }
    if ($BootstrapDownload.id -eq 'uv') {
        Expand-Archive -LiteralPath $BootstrapArchive -DestinationPath $BootstrapTools -Force
    } else {
        & tar.exe -xzf $BootstrapArchive --strip-components 1 -C $BootstrapPython
        if ($LASTEXITCODE -ne 0) { throw 'Private Python extraction failed.' }
    }
    if (!(Test-Path -LiteralPath $BootstrapTarget)) { throw 'Private runtime extraction did not produce the expected executable.' }
}
Write-Host 'Private Python and uv are ready. No global installation was changed.'
