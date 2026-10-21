$ErrorActionPreference = 'Stop'
$OpenGymProject = Split-Path $PSScriptRoot
$OpenGymTestOutput = Join-Path $OpenGymProject 'data\cache\desktop-tests'
New-Item -ItemType Directory -Path $OpenGymTestOutput -Force | Out-Null
$OpenGymCompiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$OpenGymTestExe = Join-Path $OpenGymTestOutput 'TrayChecks.exe'
& $OpenGymCompiler /nologo /target:exe /platform:x64 /codepage:65001 /main:OpenGymDesktop.TrayChecks "/out:$OpenGymTestExe" `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Management.dll `
    /reference:System.Web.Extensions.dll /reference:System.Core.dll `
    "$OpenGymProject\app\desktop\OpenGymTray.cs" "$PSScriptRoot\desktop\TrayChecks.cs"
if ($LASTEXITCODE -ne 0) { throw 'Desktop test build failed.' }
& $OpenGymTestExe $OpenGymProject
if ($LASTEXITCODE -ne 0) { throw 'Desktop lifecycle checks failed.' }
