param([switch]$Disable)
$ErrorActionPreference = 'Stop'
$OpenGymSettingsFile = Join-Path (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent) 'data\settings.json'
$OpenGymTailscaleEnabled = Test-Path -LiteralPath (Join-Path $PSScriptRoot 'phone-access.json')
if (Test-Path -LiteralPath $OpenGymSettingsFile) {
    $OpenGymSettings = Get-Content -LiteralPath $OpenGymSettingsFile -Raw | ConvertFrom-Json
    $OpenGymTailscaleEnabled = [bool]$OpenGymSettings.tailscale.enabled
}
if (!$Disable -and !$OpenGymTailscaleEnabled) {
    Write-Host 'Tailscale phone access is off. Enable it in OpenGym settings.'
    exit 0
}
$MossTsCommand = Get-Command tailscale.exe -ErrorAction SilentlyContinue
$MossTsExe = if ($MossTsCommand) { $MossTsCommand.Source } else { Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe' }
if (!(Test-Path -LiteralPath $MossTsExe)) { throw 'Connect this PC to Tailscale first.' }
$MossPhoneFile = Join-Path $PSScriptRoot 'phone-access.json'
if (!$Disable) {
    $MossTsService = Get-Service -Name Tailscale -ErrorAction Stop
    if ($MossTsService.Status -eq 'Stopped') { $MossTsService.Start() }
    if ($MossTsService.Status -eq 'Paused') { $MossTsService.Continue() }
    $MossTsService.WaitForStatus('Running', [TimeSpan]::FromSeconds(10))
}
$MossTsRaw = & $MossTsExe status --json
if ($LASTEXITCODE -ne 0) { throw 'Could not read Tailscale connection status. Open Tailscale on this PC and try again.' }
$MossTsState = $MossTsRaw | ConvertFrom-Json
if (!$Disable -and $MossTsState.BackendState -ne 'Running') {
    if ($MossTsState.BackendState -eq 'NeedsLogin') { throw 'Sign in to Tailscale on this PC, then open Start OpenGym again.' }
    if ($MossTsState.BackendState -eq 'NeedsMachineAuth') { throw 'This PC needs approval in your Tailscale account before phone access can start.' }
    Write-Host 'Reconnecting this PC to its existing tailnet...'
    # Timeout is not a preference flag: the existing network settings are kept.
    & $MossTsExe up --timeout=20s
    if ($LASTEXITCODE -ne 0) { throw 'Tailscale could not connect within 20 seconds. Open Tailscale on this PC and try again.' }
    $MossTsRaw = & $MossTsExe status --json
    if ($LASTEXITCODE -ne 0) { throw 'Could not check the Tailscale connection after reconnecting.' }
    $MossTsState = $MossTsRaw | ConvertFrom-Json
}
if ($MossTsState.BackendState -ne 'Running') { throw 'Tailscale is not connected. Open Tailscale on this PC and try again.' }
$MossTsDns = $MossTsState.Self.DNSName.TrimEnd('.')
if (!$MossTsDns) { throw 'Tailscale has not assigned this PC a phone address yet. Try again after it finishes connecting.' }
$MossServeRaw = & $MossTsExe serve status --json
if ($LASTEXITCODE -ne 0) { throw 'Could not read Tailscale Serve settings.' }
$MossServe = $MossServeRaw | ConvertFrom-Json
$MossWebProperties = if ($MossServe.Web) { $MossServe.Web.PSObject.Properties } else { $null }
$MossTcpProperties = if ($MossServe.TCP) { $MossServe.TCP.PSObject.Properties } else { $null }
$MossPort = 9443
if (Test-Path -LiteralPath $MossPhoneFile) {
    $MossSavedPhone = Get-Content -LiteralPath $MossPhoneFile -Raw | ConvertFrom-Json
    if ($MossSavedPhone.https_port) { $MossPort = [int]$MossSavedPhone.https_port }
}
if ($Disable) {
    $MossHostKey = "$($MossTsDns):$MossPort"
    $MossEntry = if ($MossWebProperties) { $MossWebProperties[$MossHostKey] } else { $null }
    if ($MossEntry -and $MossEntry.Value.Handlers.'/'.Proxy -eq 'http://127.0.0.1:7861') {
        & $MossTsExe serve --https=$MossPort off
        if ($LASTEXITCODE -ne 0) { throw 'Tailscale could not disable this studio endpoint.' }
    }
    if ($MossSavedPhone) {
        $MossSavedPhone.url = ''
        $MossSavedPhone | ConvertTo-Json | Set-Content -LiteralPath $MossPhoneFile -Encoding UTF8
    }
    Write-Host 'Studio phone access is off. Other Tailscale services are unchanged.'
    exit 0
}
while ($true) {
    $MossHostKey = "$($MossTsDns):$MossPort"
    $MossEntry = if ($MossWebProperties) { $MossWebProperties[$MossHostKey] } else { $null }
    $MossTcpEntry = if ($MossTcpProperties) { $MossTcpProperties[[string]$MossPort] } else { $null }
    if (!$MossTcpEntry -or ($MossEntry -and $MossEntry.Value.Handlers.'/'.Proxy -eq 'http://127.0.0.1:7861')) { break }
    $MossPort++
    if ($MossPort -gt 9499) { throw 'No free studio HTTPS port was found between 9443 and 9499.' }
}
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot 'logs') | Out-Null
$MossServeRaw | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'logs\tailscale-serve-before-enable.json') -Encoding UTF8
& $MossTsExe serve --bg --https=$MossPort http://127.0.0.1:7861
if ($LASTEXITCODE -ne 0) { throw 'Tailscale Serve could not be enabled.' }
$MossPhone = [ordered]@{url="https://$($MossTsDns):$MossPort";local_url='http://127.0.0.1:7861';tailscale_ip=@($MossTsState.Self.TailscaleIPs)[0];https_port=$MossPort;flask_port=7861}
$MossPhone | ConvertTo-Json | Set-Content -LiteralPath $MossPhoneFile -Encoding UTF8
Write-Host "Phone studio: $($MossPhone.url)"
Write-Host 'Keep Tailscale connected on your phone while using OpenGym.'
