$QwenRoot = $PSScriptRoot
Set-Location -LiteralPath $QwenRoot
foreach ($QwenFolder in @('cache\uv','cache\temp','cache\huggingface','logs','inputs','tools','runtime')) {
    New-Item -ItemType Directory -Force -Path (Join-Path $QwenRoot $QwenFolder) | Out-Null
}
New-Item -ItemType Directory -Force -Path (Join-Path (Split-Path (Split-Path $QwenRoot)) 'outputs\Qwen-Image') | Out-Null
$env:UV_CACHE_DIR = Join-Path $QwenRoot 'cache\uv'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $QwenRoot 'runtime'
$env:UV_PYTHON_BIN_DIR = Join-Path $QwenRoot 'tools'
$env:TEMP = Join-Path $QwenRoot 'cache\temp'
$env:TMP = $env:TEMP
$env:HF_HOME = Join-Path $QwenRoot 'cache\huggingface'
$env:CUDA_CACHE_PATH = Join-Path $QwenRoot 'cache\cuda'
$env:TORCH_EXTENSIONS_DIR = Join-Path $QwenRoot 'cache\torch\extensions'
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONUTF8 = '1'
$env:UV_HTTP_TIMEOUT = '300'
$env:UV_HTTP_CONNECT_TIMEOUT = '120'
function Get-QwenPython {
    $QwenRuntime = Get-ChildItem -LiteralPath (Join-Path $QwenRoot 'runtime') -Directory |
        Where-Object { $_.Name -like 'cpython-3.12.*-windows-x86_64-none' -and !$_.LinkType } |
        Sort-Object Name -Descending | Select-Object -First 1
    if ($QwenRuntime) { return Join-Path $QwenRuntime.FullName 'python.exe' }
    return $null
}
