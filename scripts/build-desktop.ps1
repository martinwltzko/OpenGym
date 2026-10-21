$ErrorActionPreference = 'Stop'
$OpenGymRoot = Split-Path -Parent $PSScriptRoot
$OpenGymCompiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path -LiteralPath $OpenGymCompiler)) { throw 'Windows .NET Framework 4.x compiler is missing.' }
$OpenGymSource = Join-Path $OpenGymRoot 'app\desktop'
$OpenGymIcon = Join-Path $OpenGymRoot 'app\web\branding\favicon.ico'
$OpenGymOutput = Join-Path $OpenGymRoot 'OpenGym.exe'
& $OpenGymCompiler /nologo /target:winexe /platform:x64 /optimize+ /utf8output /codepage:65001 "/out:$OpenGymOutput" `
    "/win32icon:$OpenGymIcon" "/win32manifest:$OpenGymSource\app.manifest" "/resource:$OpenGymIcon,OpenGym.ico" `
    /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Management.dll `
    /reference:System.Web.Extensions.dll /reference:System.Core.dll "$OpenGymSource\OpenGymTray.cs"
if ($LASTEXITCODE -ne 0) { throw 'OpenGym desktop build failed.' }
Get-Item -LiteralPath $OpenGymOutput | Select-Object Name,Length,LastWriteTime
