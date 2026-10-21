$MossRoot = $PSScriptRoot
Set-Location -LiteralPath $MossRoot
$MossFolders = @('cache\uv', 'cache\temp', 'cache\huggingface', 'logs', 'tools', 'runtime')
foreach ($MossFolder in $MossFolders) {
    New-Item -ItemType Directory -Force -Path (Join-Path $MossRoot $MossFolder) | Out-Null
}
New-Item -ItemType Directory -Force -Path (Join-Path (Split-Path (Split-Path $MossRoot)) 'outputs\MOSS') | Out-Null
$env:UV_CACHE_DIR = Join-Path $MossRoot 'cache\uv'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $MossRoot 'runtime'
$env:UV_PYTHON_BIN_DIR = Join-Path $MossRoot 'tools'
$env:TEMP = Join-Path $MossRoot 'cache\temp'
$env:TMP = $env:TEMP
$env:HF_HOME = Join-Path $MossRoot 'cache\huggingface'
$env:CUDA_CACHE_PATH = Join-Path $MossRoot 'cache\cuda'
$env:TORCH_EXTENSIONS_DIR = Join-Path $MossRoot 'cache\torch\extensions'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONUTF8 = '1'
$env:UV_HTTP_TIMEOUT = '300'
$env:UV_HTTP_CONNECT_TIMEOUT = '120'

function Get-MossPython {
    # Find the real runtime directory, avoiding uv's absolute Windows junction so this folder can move.
    $MossRuntime = Get-ChildItem -LiteralPath (Join-Path $MossRoot 'runtime') -Directory |
        Where-Object { $_.Name -like 'cpython-3.12.*-windows-x86_64-none' -and !$_.LinkType } |
        Sort-Object Name -Descending | Select-Object -First 1
    if ($MossRuntime) { return Join-Path $MossRuntime.FullName 'python.exe' }
    return $null
}
