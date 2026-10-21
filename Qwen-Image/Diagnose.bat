@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ". '%~dp0environment.ps1'; $QwenPython = Get-QwenPython; if (!$QwenPython) { throw 'Run Install.bat first.' }; & $QwenPython -s -u '%~dp0diagnose.py'; exit $LASTEXITCODE"
pause
