@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0environment.ps1'; $MossPython = Get-MossPython; if ($MossPython) { & $MossPython -s diagnose.py } else { Write-Host 'Python missing. Run Install.bat.' }"
pause
