@echo off
for /d %%P in ("%~dp0..\MOSS\runtime\cpython-3.12.*-windows-x86_64-none") do set "AUDIO_PYTHON=%%~fP\python.exe"
"%AUDIO_PYTHON%" -s -u "%~dp0install.py" %*
pause
