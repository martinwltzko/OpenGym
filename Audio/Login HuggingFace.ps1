$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$AudioRoot = $PSScriptRoot
$AudioCredentials = Join-Path $AudioRoot 'credentials'
New-Item -ItemType Directory -Path $AudioCredentials -Force | Out-Null
Write-Host 'Hugging Face: Read-Token lokal hinterlegen (wird nicht angezeigt).'
Write-Host 'Token erstellen: https://huggingface.co/settings/tokens'
$AudioSecureToken = Read-Host 'Read-Token' -AsSecureString
$AudioTokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($AudioSecureToken)
try {
    $AudioToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($AudioTokenPointer).Trim()
    if (!$AudioToken.StartsWith('hf_')) { throw 'Kein gueltiger Hugging-Face-Token.' }
    $AudioTokenBytes = [Text.Encoding]::UTF8.GetBytes($AudioToken)
    $AudioProtected = [Security.Cryptography.ProtectedData]::Protect($AudioTokenBytes, $null, [Security.Cryptography.DataProtectionScope]::CurrentUser)
    [IO.File]::WriteAllBytes((Join-Path $AudioCredentials 'huggingface.dpapi'), $AudioProtected)
    [Array]::Clear($AudioTokenBytes,0,$AudioTokenBytes.Length)
    $AudioToken = $null
    Write-Host 'Gespeichert. Nur dein Windows-Benutzer kann diese lokale Datei entschluesseln.'
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($AudioTokenPointer)
    $AudioSecureToken.Dispose()
}
